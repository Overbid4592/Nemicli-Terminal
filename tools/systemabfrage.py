"""
systemabfrage.py - feste, nur lesende Systemabfragen für das Werkzeug `abfragen`.

Alles läuft im eigenen Prozess (psutil, winreg, wintrust, wevtapi) – es wird
kein Kindprozess gestartet. Welche Abfrage, bestimmt das Feld `was`.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import os
import platform
import re
import time
from pathlib import Path

import psutil

try:
    import winreg
except ImportError:                       # pragma: no cover
    winreg = None

MAX_ZEILEN = 300

ARTEN = {
    "prozesse":     "laufende Prozesse (filter: Text im Namen/Pfad)",
    "prozess":      "ein Prozess im Detail (pid) – Pfad, Kommandozeile, Eltern, Signatur, Verbindungen",
    "verbindungen": "Netzverbindungen mit Prozess (filter: Text, Port oder pid)",
    "dienste":      "Windows-Dienste (filter: Text; mit filter auch Pfad und Starttyp)",
    "autostart":    "Run/RunOnce-Einträge in HKCU/HKLM",
    "aufgaben":     "geplante Aufgaben (filter: Text)",
    "software":     "installierte Programme (filter: Text)",
    "signatur":     "Authenticode-Signatur einer Datei (pfad)",
    "hash":         "SHA-256 einer Datei (pfad)",
    "datei":        "Größe und Zeitstempel einer Datei (pfad)",
    "registry":     "Unterschlüssel eines Registry-Schlüssels (schluessel); Werte nur unter Autostart, Dienste, "
                    "Uninstall, Winlogon, IFEO, Richtlinien",
    "laufwerke":    "Laufwerke mit Belegung",
    "system":       "Betriebssystem, Laufzeit, CPU, Arbeitsspeicher, Grafikkarten, Rechenweg lokaler Modelle",
    "netz":         "Netzwerkadapter mit Adressen und Zählern",
    "ereignisse":   "Ereignisprotokoll (kanal, optional id, anzahl)",
    "nutzer":       "angemeldete Benutzer",
    "umgebung":     "Umgebungsvariablen für Ordner und System (filter: Name); andere werden nicht genannt",
    "proxy":        "Proxy-Einstellungen des Benutzers (ohne Zugangsdaten)",
}

_ALIASE = {
    "prozessliste": "prozesse", "processes": "prozesse", "process": "prozess",
    "netzwerk": "netz", "verbindung": "verbindungen", "connections": "verbindungen",
    "ports": "verbindungen", "dienst": "dienste", "services": "dienste",
    "aufgabe": "aufgaben", "tasks": "aufgaben", "programme": "software",
    "sha256": "hash", "registrierung": "registry", "reg": "registry",
    "laufwerk": "laufwerke", "datentraeger": "laufwerke", "ereignis": "ereignisse",
    "events": "ereignisse", "benutzer": "nutzer",
    "umgebungsvariablen": "umgebung", "umgebungsvariable": "umgebung", "variablen": "umgebung", "env": "umgebung",
    "environment": "umgebung", "proxies": "proxy", "proxy_einstellungen": "proxy", "proxyeinstellungen": "proxy",
}

_HIVES = {
    "HKLM": "HKEY_LOCAL_MACHINE", "HKCU": "HKEY_CURRENT_USER", "HKCR": "HKEY_CLASSES_ROOT",
    "HKU": "HKEY_USERS", "HKCC": "HKEY_CURRENT_CONFIG",
}


class AbfrageFehler(ValueError):
    pass


def hilfe() -> str:
    return "Mögliche Werte für 'was':\n" + "\n".join(f"  {k:<13} {v}" for k, v in ARTEN.items())


def _unbekannt(roh) -> str:
    """Kurze Meldung in einer Zeile: nächstliegender Name, sonst alle Namen."""
    import difflib
    name = str(roh or "").strip()[:40]
    nah = difflib.get_close_matches(name.lower(), [*ARTEN, *_ALIASE], n=1, cutoff=0.75)
    if nah:
        return f"Unbekannte Abfrage '{name}'. Meintest du '{_ALIASE.get(nah[0], nah[0])}'?"
    return f"Unbekannte Abfrage '{name}'. Es gibt: " + ", ".join(ARTEN) + "."


def art(roh: str) -> str | None:
    w = str(roh or "").strip().lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    w = _ALIASE.get(w, w)
    return w if w in ARTEN else None


def _passt(filt: str, *teile) -> bool:
    if not filt:
        return True
    f = filt.lower()
    return any(f in str(t or "").lower() for t in teile)


def _zeit(t: float | None) -> str:
    if not t:
        return "–"
    return _dt.datetime.fromtimestamp(t).strftime("%d.%m.%Y %H:%M:%S")


def _mb(n: float | int | None) -> str:
    return f"{(n or 0) / 1048576:.0f} MB"


def _gb(n: float | int | None) -> str:
    return f"{(n or 0) / 1073741824:.1f} GB"


def _kuerzen(zeilen: list[str], was: str) -> str:
    if not zeilen:
        return "(keine Treffer)"
    if len(zeilen) > MAX_ZEILEN:
        rest = len(zeilen) - MAX_ZEILEN
        zeilen = zeilen[:MAX_ZEILEN] + [f"… {rest} weitere – mit 'filter' eingrenzen."]
    return "\n".join(zeilen)


def _int(v, vorgabe: int | None = None) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return vorgabe


# ---------------------------------------------------------------------------
# Prozesse
# ---------------------------------------------------------------------------

def prozesse(filt: str = "") -> str:
    zeilen = []
    for p in psutil.process_iter(["pid", "ppid", "name", "exe", "memory_info"], ad_value=None):
        i = p.info
        if not _passt(filt, i.get("name"), i.get("exe"), i.get("pid")):
            continue
        mem = i.get("memory_info")
        zeilen.append(f"{i['pid']:>6}  {i.get('name') or '?':<32} eltern {i.get('ppid') or 0:>6}  "
                      f"{_mb(mem.rss if mem else 0):>8}  {i.get('exe') or ''}")
    zeilen.sort(key=lambda z: z[8:40].lower())
    kopf = f"{'PID':>6}  {'Name':<32} {'Eltern':>13}  {'RAM':>8}  Pfad"
    return kopf + "\n" + _kuerzen(zeilen, "prozesse") if zeilen else "(keine Treffer)"


def prozess(pid: int | None, filt: str = "") -> str:
    if pid is None:
        if not filt:
            raise AbfrageFehler("Für 'prozess' fehlt 'pid' (oder ein Name in 'filter').")
        treffer = [p for p in psutil.process_iter(["name"]) if _passt(filt, p.info.get("name"))]
        if not treffer:
            return f"Kein Prozess mit '{filt}' im Namen."
        if len(treffer) > 1:
            return (f"{len(treffer)} Prozesse passen – nimm 'pid':\n"
                    + "\n".join(f"  {p.pid}  {p.info.get('name')}" for p in treffer[:40]))
        pid = treffer[0].pid
    try:
        p = psutil.Process(pid)
    except (psutil.NoSuchProcess, ValueError):          # ValueError: negative PID
        return f"Kein Prozess mit PID {pid}."

    def feld(fn, vorgabe="(kein Zugriff)"):
        try:
            return fn()
        except (psutil.AccessDenied, psutil.ZombieProcess, OSError):
            return vorgabe
        except psutil.NoSuchProcess:
            return "(beendet)"

    exe = feld(p.exe, "")
    eltern = feld(p.ppid, 0)
    eltern_name = ""
    if eltern:
        try:
            eltern_name = psutil.Process(eltern).name()
        except (psutil.Error, OSError):
            eltern_name = "(nicht mehr da)"
    cmd = feld(p.cmdline, [])
    zeilen = [
        f"Name:        {feld(p.name)}",
        f"PID:         {pid}",
        f"Pfad:        {exe or '(kein Zugriff)'}",
        f"Kommando:    {' '.join(cmd) if isinstance(cmd, list) else cmd}",
        f"Eltern:      {eltern} {eltern_name}",
        f"Gestartet:   {_zeit(feld(p.create_time, 0))}",
        f"Benutzer:    {feld(p.username)}",
        f"RAM:         {_mb(getattr(feld(p.memory_info, None), 'rss', 0))}",
    ]
    if exe:
        zeilen.append(f"Signatur:    {_signatur_zeile(exe)}")
    try:
        verb = p.net_connections(kind="inet")
    except (psutil.Error, OSError):
        verb = []
    if verb:
        zeilen.append("Verbindungen:")
        for c in verb[:40]:
            zeilen.append("  " + _verbindung_text(c))
    return "\n".join(zeilen)


# ---------------------------------------------------------------------------
# Netz
# ---------------------------------------------------------------------------

def _adresse(a) -> str:
    if not a:
        return "-"
    return f"[{a.ip}]:{a.port}" if ":" in a.ip else f"{a.ip}:{a.port}"


def _verbindung_text(c, namen: dict | None = None) -> str:
    art_ = "TCP" if c.type == 1 else "UDP"
    pid = getattr(c, "pid", None)              # Process.net_connections() liefert Einträge ohne pid
    name = (namen or {}).get(pid, "")
    wer = f"{pid or 0} {name}".strip() if pid is not None else name
    return f"{art_}  {_adresse(c.laddr):<28} → {_adresse(c.raddr):<28} {c.status or '':<12} {wer}"


def verbindungen(filt: str = "", pid: int | None = None) -> str:
    try:
        alle = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError) as exc:
        return f"Verbindungen nicht lesbar: {exc}"
    namen: dict[int, str] = {}
    for p in psutil.process_iter(["name"]):
        namen[p.pid] = p.info.get("name") or ""
    zeilen = []
    for c in alle:
        if pid is not None and c.pid != pid:
            continue
        text = _verbindung_text(c, namen)
        if not _passt(filt, text):
            continue
        zeilen.append(text)
    zeilen.sort()
    return _kuerzen(zeilen, "verbindungen")


def netz() -> str:
    adressen = psutil.net_if_addrs()
    status = psutil.net_if_stats()
    zaehler = psutil.net_io_counters(pernic=True)
    zeilen = []
    for name in sorted(adressen):
        st = status.get(name)
        an = "an" if st and st.isup else "aus"
        tempo = f"{st.speed} Mbit/s" if st and st.speed else ""
        zeilen.append(f"{name}  ({an}{', ' + tempo if tempo else ''})")
        for a in adressen[name]:
            if a.family in (2, 23):             # AF_INET, AF_INET6
                zeilen.append(f"    {a.address}")
        z = zaehler.get(name)
        if z:
            zeilen.append(f"    empfangen {_mb(z.bytes_recv)} · gesendet {_mb(z.bytes_sent)}")
    return _kuerzen(zeilen, "netz")


# ---------------------------------------------------------------------------
# Dienste, Autostart, Aufgaben, Software, Nutzer
# ---------------------------------------------------------------------------

def dienste(filt: str = "") -> str:
    if not hasattr(psutil, "win_service_iter"):
        return "Dienste gibt es nur unter Windows."
    zeilen = []
    for s in psutil.win_service_iter():
        try:
            name, anzeige = s.name(), s.display_name()
            if not _passt(filt, name, anzeige):
                continue
            if filt:
                d = s.as_dict()
                zeilen.append(f"{name:<32} {d.get('status', ''):<9} {d.get('start_type', ''):<9} "
                              f"{anzeige}\n    {d.get('binpath', '')}")
            else:
                zeilen.append(f"{name:<32} {s.status():<9} {anzeige}")
        except (psutil.Error, OSError):
            continue
    return _kuerzen(zeilen, "dienste")


def _inventar():
    from wache.inventar import Inventar
    return Inventar(mit_aufgaben=True)


def autostart() -> str:
    inv = _inventar()
    zeilen = [f"{e.name}  →  {e.detail}" for e in inv.autostart()]
    zeilen += [f"(Fehler) {f}" for f in inv.fehler]
    return _kuerzen(zeilen, "autostart")


def aufgaben(filt: str = "") -> str:
    inv = _inventar()
    zeilen = []
    for e in inv.aufgaben():
        if not _passt(filt, e.name):
            continue
        zeilen.append(f"{e.name}  ·  {e.extra.get('status', '')}  ·  nächster: {e.extra.get('naechster', '')}")
    zeilen += [f"(Fehler) {f}" for f in inv.fehler]
    return _kuerzen(zeilen, "aufgaben")


def software(filt: str = "") -> str:
    inv = _inventar()
    zeilen = []
    for e in inv.software():
        if not _passt(filt, e.name, e.detail):
            continue
        zeilen.append(f"{e.name}  {e.detail}".rstrip())
    zeilen.sort(key=str.lower)
    return _kuerzen(zeilen, "software")


def nutzer() -> str:
    zeilen = [f"{u.name}  seit {_zeit(u.started)}  {u.host or ''}".rstrip() for u in psutil.users()]
    return _kuerzen(zeilen, "nutzer")


# ---------------------------------------------------------------------------
# Umgebung und Proxy
# ---------------------------------------------------------------------------

# Nur diese Variablen: In anderen stehen oft Schlüssel und Kennwörter.
_UMGEBUNG_FREI = ("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "PUBLIC",
                  "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "SystemDrive", "SystemRoot", "windir", "ComSpec",
                  "OS", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "PATH", "PATHEXT", "PSModulePath")


def umgebung(filt: str = "") -> str:
    f = filt.strip().strip("%$").lower().removeprefix("env:")
    zeilen = []
    for name in _UMGEBUNG_FREI:
        wert = os.environ.get(name)
        if wert is not None and (not f or f in name.lower() or f == wert.lower()):
            zeilen.append(f"{name} = {schwaerzen(wert)}")
    if not zeilen:
        return f"'{filt}' ist nicht gesetzt oder wird nicht genannt (nur Ordner- und Systemangaben)."
    return _kuerzen(zeilen, "umgebung")


def _ohne_zugangsdaten(text: str) -> str:
    """name:kennwort@ und den Abfrageteil einer Adresse entfernen."""
    text = re.sub(r"[^/\s;=@]+(?::[^/\s;@]*)?@", "[Zugangsdaten entfernt]@", str(text))
    return schwaerzen(re.sub(r"\?\S*", "?…", text))


def proxy() -> str:
    zeilen = []
    if winreg is not None:
        werte = {}
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as k:
                for name in ("ProxyEnable", "ProxyServer", "ProxyOverride", "AutoConfigURL"):
                    try:
                        werte[name] = winreg.QueryValueEx(k, name)[0]
                    except FileNotFoundError:
                        pass
            zeilen.append("Windows-Proxy: " + ("an" if werte.get("ProxyEnable") else "aus"))
            for name, text in (("ProxyServer", "Server"), ("ProxyOverride", "Ausnahmen"),
                               ("AutoConfigURL", "Setup-Skript")):
                if werte.get(name):
                    zeilen.append(f"  {text}: {_ohne_zugangsdaten(werte[name])}")
        except OSError as exc:
            zeilen.append(f"Windows-Proxy: nicht lesbar ({exc})")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        if os.environ.get(name):
            zeilen.append(f"{name} = {_ohne_zugangsdaten(os.environ[name])}")
    zeilen.append("(Nicht enthalten: Proxy der Windows-Dienste und eigene Einstellungen einzelner Programme)")
    return "\n".join(zeilen)


# ---------------------------------------------------------------------------
# Dateien
# ---------------------------------------------------------------------------

def _signatur_zeile(pfad: str) -> str:
    try:
        from wache.herkunft import signatur_zeile
        return signatur_zeile(pfad) or "nicht prüfbar"
    except Exception as exc:
        return f"nicht prüfbar ({exc})"


def _datei_pfad(pfad: str) -> Path:
    if not str(pfad or "").strip():
        raise AbfrageFehler("Es fehlt 'pfad'.")
    p = Path(os.path.expandvars(str(pfad).strip().strip('"')))
    if str(p).replace("/", "\\").startswith("\\\\") and not str(p).startswith("\\\\?\\"):
        # Schon das Nachsehen schickt die Windows-Anmeldung an den fremden Rechner.
        raise AbfrageFehler("Netzwerkpfade (\\\\rechner\\…) frage ich nicht ab.")
    if not p.is_file():
        raise AbfrageFehler(f"Keine Datei: {p}")
    return p


def signatur(pfad: str) -> str:
    p = _datei_pfad(pfad)
    from wache.herkunft import eigene_summe
    return "\n".join(z for z in (str(p), _signatur_zeile(str(p)), eigene_summe(str(p))) if z)


def sha256(pfad: str) -> str:
    p = _datei_pfad(pfad)
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return f"SHA-256  {h.hexdigest().upper()}\n{p}"


def datei(pfad: str) -> str:
    p = _datei_pfad(pfad)
    st = p.stat()
    return "\n".join([
        f"Datei:     {p}",
        f"Größe:     {st.st_size:,} Bytes".replace(",", "."),
        f"Geändert:  {_zeit(st.st_mtime)}",
        f"Erstellt:  {_zeit(st.st_ctime)}",
    ])


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

def _schluessel_teilen(roh: str):
    s = str(roh or "").strip().strip('"').replace("/", "\\")
    s = re.sub(r"^(Registry::|Microsoft\.PowerShell\.Core\\Registry::)", "", s, flags=re.I)
    s = re.sub(r"^(HK[A-Z]{1,3}):", r"\1", s, flags=re.I)
    kopf, _, rest = s.partition("\\")
    hive = _HIVES.get(kopf.upper(), kopf.upper())
    if not hive.startswith("HKEY_") or not hasattr(winreg, hive):
        raise AbfrageFehler(f"Unbekannter Registry-Zweig '{kopf}'. Beispiel: HKLM\\SOFTWARE\\Microsoft")
    return getattr(winreg, hive), rest.strip("\\"), hive


# Zweige, deren Werte die KI lesen darf: Autostart, Dienste, Installiertes, Anmeldung, Umleitungen beim
# Programmstart, Richtlinien – was eine Systemprüfung braucht. Unter allen anderen Schlüsseln (Zugangsdaten,
# Browser-, Programm-Einstellungen …) sieht sie nur die Namen der Unterschlüssel.
KI_ZWEIGE = tuple(z.lower() for z in (
    r"Software\Microsoft\Windows\CurrentVersion\Run",            # auch RunOnce, RunOnceEx, RunServices…
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
    r"Software\Microsoft\Windows\CurrentVersion\Policies",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
    r"Software\Microsoft\Windows\CurrentVersion\App Paths",
    r"Software\Microsoft\Windows NT\CurrentVersion\Winlogon",
    "=" + r"Software\Microsoft\Windows NT\CurrentVersion",        # nur die Werte selbst (Windows-Version)
    r"Software\Microsoft\Windows NT\CurrentVersion\Image File Execution Options",
    r"Software\Microsoft\Windows NT\CurrentVersion\SilentProcessExit",
    r"Software\Microsoft\Windows NT\CurrentVersion\Windows",     # AppInit_DLLs, Load, Run
    r"Software\Microsoft\Windows NT\CurrentVersion\Schedule\TaskCache",
    r"Software\Microsoft\Active Setup\Installed Components",
    r"Software\Policies",
    r"System\CurrentControlSet\Services",
    r"System\CurrentControlSet\Control\Session Manager",          # BootExecute, KnownDLLs, AppCertDlls
))
_WOW = re.compile(r"(?i)^software\\(wow6432node)\\")
_ZUFALL_TEIL = re.compile(r"[A-Za-z0-9+/=_\-]{32,}")
_GUID = re.compile(r"^\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?$")


def ki_zweig(pfad: str) -> bool:
    """Liegt der Schlüssel (ohne Hive) in einem Zweig, dessen Werte die KI lesen darf?"""
    p = _WOW.sub("software\\\\", str(pfad or "").strip("\\")).lower()
    p = re.sub(r"^system\\controlset\d{3}\\", r"system\\currentcontrolset\\", p)
    return any(p == z[1:] if z.startswith("=") else                  # "=…": nur genau dieser Schlüssel
               p == z or p.startswith(z + "\\") or (z.endswith("\\run") and p.startswith(z)) for z in KI_ZWEIGE)


def _entropie(text: str) -> float:
    import math
    n = len(text)
    if not n:
        return 0.0
    haeufig: dict[str, int] = {}
    for c in text:
        haeufig[c] = haeufig.get(c, 0) + 1
    return -sum(k / n * math.log2(k / n) for k in haeufig.values())


def schwaerzen(text: str) -> str:
    """Lange zufällig wirkende Teile (Schlüssel, Token, Kennwörter) unkenntlich machen – GUIDs bleiben."""
    def ersetzen(m):
        t = m.group(0)
        if _GUID.match(t) or _entropie(t) < 3.5 or not (any(c.isdigit() for c in t) and any(c.isalpha() for c in t)):
            return t
        return f"[geschwärzt: {len(t)} Zeichen]"
    return _ZUFALL_TEIL.sub(ersetzen, text)


def registry(schluessel: str, *, nutzer: bool = False) -> str:
    """Werte und Unterschlüssel. Für die KI (Standard) nur in KI_ZWEIGE mit Werten (lange zufällige Werte
    geschwärzt), sonst nur die Namen der Unterschlüssel. `nutzer=True`: alles wie angefragt."""
    if winreg is None:
        return "Registry gibt es nur unter Windows."
    if not str(schluessel or "").strip():
        raise AbfrageFehler("Es fehlt 'schluessel', z.B. HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run")
    wurzel, pfad, hive = _schluessel_teilen(schluessel)
    werte_zeigen = nutzer or ki_zweig(pfad)
    try:
        k = winreg.OpenKey(wurzel, pfad, 0, winreg.KEY_READ)
    except FileNotFoundError:
        return f"Schlüssel nicht vorhanden: {hive}\\{pfad}"
    except PermissionError:
        return f"Kein Lesezugriff: {hive}\\{pfad}"
    zeilen = [f"{hive}\\{pfad}"]
    if not werte_zeigen:
        zeilen.append("  (Werte nicht angezeigt: außerhalb der Zweige für Autostart, Dienste, Installiertes, "
                      "Anmeldung, Startumleitungen und Richtlinien – nur die Unterschlüssel)")
    with k:
        i = 0
        while werte_zeigen:
            try:
                name, wert, _typ = winreg.EnumValue(k, i)
            except OSError:
                break
            text = wert.hex() if isinstance(wert, bytes) else str(wert)
            if not nutzer:
                text = schwaerzen(text)
            zeilen.append(f"  {name or '(Standard)'} = {text[:400]}")
            i += 1
        i, unter = 0, []
        while True:
            try:
                unter.append(winreg.EnumKey(k, i))
            except OSError:
                break
            i += 1
    if unter:
        zeilen.append(f"Unterschlüssel ({len(unter)}):")
        zeilen += [f"  {u}" for u in unter]
    return _kuerzen(zeilen, "registry")


# ---------------------------------------------------------------------------
# System, Laufwerke
# ---------------------------------------------------------------------------

def system() -> str:
    ram = psutil.virtual_memory()
    boot = psutil.boot_time()
    stunden = (time.time() - boot) / 3600
    cpu, extra = platform.processor(), []
    try:
        import systemprofil                      # echter CPU-Name, Grafikkarten, Rechenweg
        p = systemprofil.erkennen(prozesse=False)
        cpu = p.cpu if p.cpu != "?" else cpu
        extra = [z.replace(":", ":   ", 1) for z in p.zeilen() if z.startswith(("GPU", "Motor"))]
    except Exception:
        pass
    return "\n".join([
        f"System:     {platform.platform()}",
        f"Rechner:    {platform.node()}",
        f"Gestartet:  {_zeit(boot)} (seit {stunden:.1f} h)",
        f"CPU:        {cpu} · {psutil.cpu_count(logical=False)} Kerne / "
        f"{psutil.cpu_count()} Threads · Last {psutil.cpu_percent(interval=0.3):.0f} %",
        f"RAM:        {_gb(ram.used)} von {_gb(ram.total)} belegt ({ram.percent:.0f} %)",
    ] + extra)


def laufwerke() -> str:
    zeilen = []
    for t in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(t.mountpoint)
            belegt = f"{_gb(u.used)} von {_gb(u.total)} ({u.percent:.0f} %) · frei {_gb(u.free)}"
        except (PermissionError, OSError):
            belegt = "nicht lesbar"
        zeilen.append(f"{t.mountpoint:<6} {t.fstype:<6} {belegt}")
    return _kuerzen(zeilen, "laufwerke")


# ---------------------------------------------------------------------------
# Ereignisprotokoll
# ---------------------------------------------------------------------------

_KANAL_KURZ = {"system": "System", "anwendung": "Application", "application": "Application",
               "sicherheit": "Security", "security": "Security", "setup": "Setup"}
_EBENE = {"1": "Kritisch", "2": "Fehler", "3": "Warnung", "4": "Info", "0": "Info", "5": "Ausführlich"}


def ereignisse(kanal: str, ereignis_id: int | None = None, anzahl: int = 20) -> str:
    import xml.etree.ElementTree as ET
    from wache.herkunft import _evt_xml, _zeit_lokal, _daten
    k = str(kanal or "").strip() or "System"
    k = _KANAL_KURZ.get(k.lower(), k)
    anzahl = max(1, min(int(anzahl or 20), 100))
    xpath = f"*[System[(EventID={int(ereignis_id)})]]" if ereignis_id is not None else "*"
    roh = _evt_xml(k, xpath, grenze=anzahl)
    if not roh:
        return f"Keine Ereignisse in '{k}' (oder Kanal nicht lesbar – Sicherheit braucht Adminrechte)."
    zeilen = []
    for x in roh:
        try:
            w = ET.fromstring(x)
        except ET.ParseError:
            continue
        sys_ = {el.tag.rsplit("}", 1)[-1]: el for el in w.iter()}
        zeit = sys_.get("TimeCreated")
        _, wann = _zeit_lokal(zeit.get("SystemTime", "") if zeit is not None else "")
        quelle = sys_.get("Provider").get("Name", "") if sys_.get("Provider") is not None else ""
        eid = (sys_.get("EventID").text or "").strip() if sys_.get("EventID") is not None else ""
        ebene = _EBENE.get((sys_.get("Level").text or "").strip() if sys_.get("Level") is not None else "", "")
        daten = "; ".join(f"{a}={b}" for a, b in list(_daten(w).items())[:6] if b)
        zeilen.append(f"{wann}  {ebene:<8} {eid:>5}  {quelle}" + (f"\n    {daten[:300]}" if daten else ""))
    return _kuerzen(zeilen, "ereignisse")


# ---------------------------------------------------------------------------
# Einstieg
# ---------------------------------------------------------------------------

def ausfuehren(a: dict, *, von_hand: bool = False) -> str:
    """Führt die Abfrage aus `a` aus. AbfrageFehler bei fehlenden/falschen Feldern. Standard: Abfrage der KI
    (Werkzeug `abfragen`); `von_hand=True` für Abfragen des Nutzers ohne die Grenzen der KI."""
    w = art(a.get("was") or a.get("art") or "")
    if not w:
        raise AbfrageFehler(_unbekannt(a.get("was") or a.get("art")))
    filt = str(a.get("filter") or a.get("name") or "").strip()
    pid = _int(a.get("pid"))
    pfad = a.get("pfad") or ""
    if w == "prozesse":
        return prozesse(filt)
    if w == "prozess":
        return prozess(pid, filt)
    if w == "verbindungen":
        return verbindungen(filt, pid)
    if w == "dienste":
        return dienste(filt)
    if w == "autostart":
        return autostart()
    if w == "aufgaben":
        return aufgaben(filt)
    if w == "software":
        return software(filt)
    if w == "signatur":
        return signatur(pfad)
    if w == "hash":
        return sha256(pfad)
    if w == "datei":
        return datei(pfad)
    if w == "registry":
        return registry(a.get("schluessel") or a.get("pfad") or "", nutzer=von_hand)
    if w == "laufwerke":
        return laufwerke()
    if w == "system":
        return system()
    if w == "netz":
        return netz()
    if w == "ereignisse":
        return ereignisse(a.get("kanal") or "", _int(a.get("id")), _int(a.get("anzahl"), 20) or 20)
    if w == "nutzer":
        return nutzer()
    if w == "umgebung":
        return umgebung(filt)
    if w == "proxy":
        return proxy()
    raise AbfrageFehler(hilfe())            # pragma: no cover
