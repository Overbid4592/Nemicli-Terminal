"""Systemstand für den Vollscan (Stufe 3): Autostart, Dienste, geplante
Aufgaben, geladene Treiber und Netz – je Eintrag Programmpfad, Signatur und
Ampel.

Die Ampel ist eine Vorsortierung nach festen, im Bericht abgedruckten Punkten
(PUNKTE) – kein Urteil. Sie ordnet nur, was zuerst angesehen werden
sollte; bewertet wird wie bei Alarmen von der Persönlichkeit.

Alles nur lesend: Registry, psutil, Dienststeuerung. Einzige Ausnahme sind die
geplanten Aufgaben – deren Dateien sind ohne Adminrechte nicht lesbar, daher
`schtasks /query` (wie im Inventar).
"""

from __future__ import annotations

import csv
import io
import ipaddress
import os
import re
import subprocess

from .inventar import KONSOLE

GRUEN, GELB, ROT = "grün", "gelb", "rot"

def _system32(name: str) -> str:
    """Systemprogramm mit vollem Pfad: sonst suchte Windows zuerst im (beschreibbaren) Arbeitsordner."""
    import os
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", name)


# Ampel mit Punkten (Vorbild: Punktestufen in Loki/THOR Lite): alle zutreffenden Gründe zählen zusammen,
# der Bericht nennt sie alle – statt „die erste passende Regel gilt“. Ab ROT_AB rot, ab GELB_AB gelb.
ROT_AB, GELB_AB = 50, 15
PUNKTE = {
    "treiber_boesartig": (100, "Treiber steht mit seiner SHA-256 auf der Liste bekannter bösartiger Treiber"),
    "fehlt_nutzer": (60, "Programm fehlt in einem Nutzer-beschreibbaren Ordner (dort könnte jemand eine Datei "
                         "nachlegen)"),
    "fehlt": (25, "verwaister Eintrag: Programm fehlt (meist ein Überbleibsel einer Deinstallation)"),
    "netzwerk": (60, "Programm liegt auf einem Netzwerkpfad (\\\\rechner\\…) – nicht geprüft"),
    "signatur": (60, "Signatur passt nicht zum Inhalt (HashMismatch) oder nicht vertrauenswürdig (NotTrusted)"),
    "systemort": (-25, "liegt an einem geschützten Systemort und ist nicht neu"),
    "unsigniert": (20, "nicht gültig signiert"),
    "eigen": (-30, "NemiCLI-exe, SHA-256 stimmt mit der Liste ihrer Installation (SHA256SUMS.txt)"),
    "nutzerort": (30, "in einem Nutzer-beschreibbaren Ordner (Benutzer, ProgramData, Temp)"),
    "neu": (30, "seit dem letzten Lauf neu"),
    "treiber_luecke": (15, "Treiber mit bekannter Sicherheitslücke – eine neuere Fassung einspielen"),
    "skript": (15, "Skript als Ziel (bat, cmd, vbs, js, ps1 …)"),
    "lnk": (25, "Verknüpfung, deren Ziel sich nicht lesen ließ"),
    "hosts": (60, "hosts-Eintrag leitet auf eine öffentliche Adresse um"),
    "netzeinstellung": (25, "Proxy eingeschaltet, DNS-Server von Hand gesetzt, hosts-Sperreintrag"),
}

_SKRIPT = {".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".ps1", ".hta", ".py", ".pyw"}
# Programme, die eine andere Datei ausführen – maßgeblich ist dann diese.
_WIRTE = {"rundll32.exe", "regsvr32.exe", "wscript.exe", "cscript.exe", "mshta.exe", "cmd.exe",
          "powershell.exe", "pwsh.exe", "conhost.exe"}
_ENDUNG = r"\.(?:exe|dll|sys|com|scr|cpl|ocx|bat|cmd|vbs|vbe|js|jse|wsf|hta|ps1|py|pyw|msi)"
_PFAD_RE = re.compile(r'"([^"]+?' + _ENDUNG + r')"|([A-Za-z]:\\[^"]*?' + _ENDUNG + r')(?=[\s,"]|$)',
                      re.IGNORECASE)


# ---------------------------------------------------------------------------
# Pfade aus Befehlszeilen
# ---------------------------------------------------------------------------

def _normieren(pfad: str) -> str:
    pfad = os.path.expandvars(pfad.strip().strip('"'))
    windir = os.environ.get("SystemRoot", r"C:\Windows")
    low = pfad.lower()
    if low.startswith("\\systemroot\\"):
        pfad = windir + pfad[11:]
    elif low.startswith("\\??\\"):
        pfad = pfad[4:]
    elif low.startswith("system32\\") or low.startswith("syswow64\\"):
        pfad = os.path.join(windir, pfad)
    if pfad and not os.path.isabs(pfad) and os.sep not in pfad:
        kandidat = os.path.join(windir, "System32", pfad)
        if os.path.exists(kandidat):
            pfad = kandidat
    return pfad


def programmpfad(befehl: str) -> str:
    """Die ausgeführte Datei aus einer Befehlszeile. Bei Wirtprogrammen
    (rundll32, wscript, cmd /c …) die Datei, die sie ausführen."""
    if not befehl:
        return ""
    befehl = os.path.expandvars(befehl)
    treffer = [m.group(1) or m.group(2) for m in _PFAD_RE.finditer(befehl)]
    if not treffer:
        erstes = befehl.strip().split()[0] if befehl.strip() else ""
        return _normieren(erstes) if erstes else ""
    erstes = _normieren(treffer[0])
    if os.path.basename(erstes).lower() in _WIRTE and len(treffer) > 1:
        return _normieren(treffer[1])
    return erstes


# ---------------------------------------------------------------------------
# Sammeln
# ---------------------------------------------------------------------------

def _eintrag(art: str, name: str, pfad: str = "", detail: str = "") -> dict:
    return {"art": art, "name": name, "pfad": pfad, "detail": detail}


def verknuepfung_ziel(ziel: str, argumente: str = "") -> str:
    """Zeigt eine Verknüpfung auf ein Wirtprogramm, zählt die Datei aus ihren Argumenten."""
    if argumente and os.path.basename(_normieren(ziel)).lower() in _WIRTE:
        return programmpfad(f'"{ziel}" {argumente}') or ziel
    return ziel


def autostart() -> list[dict]:
    from .inventar import Inventar
    raus = []
    for e in Inventar(mit_aufgaben=False).autostart():
        if e.extra.get("herkunft") == "registry":
            pfad, detail = programmpfad(e.detail), e.detail
        elif e.extra.get("ziel"):                            # Verknüpfung: geprüft wird, worauf sie zeigt
            pfad = verknuepfung_ziel(e.extra["ziel"], e.extra.get("argumente") or "")
            detail = f"über Verknüpfung {e.name}" + (f" · Argumente {e.extra['argumente']}"
                                                     if e.extra.get("argumente") else "")
        else:
            pfad, detail = e.detail, e.detail
        raus.append(_eintrag("autostart", e.name, pfad, f"{e.extra.get('quelle', '')} · {detail}"[:300]))
    return raus


def _dienst_dll(name: str) -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            rf"SYSTEM\CurrentControlSet\Services\{name}\Parameters") as k:
            return _normieren(str(winreg.QueryValueEx(k, "ServiceDll")[0]))
    except OSError:
        return ""


def dienste() -> list[dict]:
    try:
        import psutil
    except ImportError:
        return []
    raus = []
    for s in getattr(psutil, "win_service_iter", lambda: [])():
        try:
            i = s.as_dict()
        except Exception:
            continue
        bin_ = i.get("binpath") or ""
        pfad = programmpfad(bin_)
        if os.path.basename(pfad).lower() == "svchost.exe":
            pfad = _dienst_dll(i.get("name", "")) or pfad
        raus.append(_eintrag("dienst", i.get("name", ""), pfad,
                             f"{i.get('start_type', '')} · {i.get('status', '')} · "
                             f"{i.get('username') or ''} · {bin_}"[:300]))
    return raus


# ---------------------------------------------------------------------------
# Geplante Aufgaben: Aktion aus der Aufgaben-XML, COM-Handler bis zur Datei
# ---------------------------------------------------------------------------
# schtasks zeigt bei COM-Handler-Aufgaben kein Programm. Welche Datei läuft, steht erst hinter der
# ClassId: klassisch in CLSID\…\InprocServer32/LocalServer32, bei Windows-Apps in PackagedCom.
# Alles ohne Adminrechte lesbar.

_TASK_NS = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
_XML_KOPF = re.compile(r"<\?xml[^>]*\?>")
_XML_NAME = re.compile(r"<!--\s*(\\[^\r\n]*?)\s*-->")
_CLSID = re.compile(r"\{[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}")
_PAKET_ORDNER = (r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel"
                 r"\Repository\Packages")
AUFGABE_TEXT = "Neue geplante Aufgabe: "


def aufgabe_aktion_aus_xml(xml: str) -> dict:
    """Erste Aktion einer Aufgaben-XML: {"art": "programm", "befehl"} oder {"art": "com", "clsid"}, sonst {}."""
    import xml.etree.ElementTree as ET
    try:
        wurzel = ET.fromstring(_XML_KOPF.sub("", str(xml or ""), count=1).strip())
    except ET.ParseError:
        return {}
    aktionen = wurzel.find(f"{_TASK_NS}Actions")
    for a in aktionen if aktionen is not None else ():
        art = a.tag.split("}")[-1]
        if art == "Exec":
            befehl = (a.findtext(f"{_TASK_NS}Command") or "").strip().strip('"')
            argumente = (a.findtext(f"{_TASK_NS}Arguments") or "").strip()
            if befehl:
                return {"art": "programm", "befehl": f'"{befehl}" {argumente}'.strip()}
        elif art == "ComHandler":
            clsid = (a.findtext(f"{_TASK_NS}ClassId") or "").strip()
            if _CLSID.fullmatch(clsid):
                return {"art": "com", "clsid": clsid.upper()}
    return {}


def _reg_wert(wurzel, pfad: str, name: str = "") -> str:
    import winreg
    try:
        with winreg.OpenKey(wurzel, pfad) as k:
            wert = winreg.QueryValueEx(k, name)[0]
    except OSError:
        return ""
    return "" if wert is None else str(wert)


def _unterschluessel(wurzel, pfad: str) -> list[str]:
    import winreg
    try:
        with winreg.OpenKey(wurzel, pfad) as k:
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return []


def _paket_version(paket: str) -> tuple:
    teile = paket.split("_")
    try:
        return tuple(int(x) for x in teile[1].split("."))
    except (IndexError, ValueError):
        return ()


def _paket_com(clsid: str) -> tuple[str, str]:
    """COM-Klasse eines App-Pakets: Datei aus DllPath oder dem Server-Eintrag, Ordner aus dem Paket-Repository."""
    import winreg
    basis = r"Software\Classes\PackagedCom"
    ersatz = ("", "")
    for wurzel in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for paket in sorted(_unterschluessel(wurzel, rf"{basis}\ClassIndex\{clsid}"), key=_paket_version, reverse=True):
            klasse = rf"{basis}\Package\{paket}\Class\{clsid}"
            datei = _reg_wert(wurzel, klasse, "DllPath")
            if not datei and (server := _reg_wert(wurzel, klasse, "ServerId")):
                datei = _reg_wert(wurzel, rf"{basis}\Package\{paket}\Server\{server}", "Executable")
            ordner = _reg_wert(winreg.HKEY_CURRENT_USER, rf"{_PAKET_ORDNER}\{paket}", "PackageRootFolder")
            if datei and ordner:
                pfad = os.path.join(ordner, datei)
                if os.path.exists(pfad):
                    return pfad, f"App-Paket {paket}"
            ersatz = ersatz if ersatz[1] else ("", f"App-Paket {paket} (Datei nicht gefunden)")
    return ersatz


def com_ziel(clsid: str) -> tuple[str, str]:
    """Datei hinter einer COM-Klasse und wo sie eingetragen ist; ("", "") wenn unbekannt.
    Reihenfolge wie bei Windows: der Benutzerzweig (HKCU) überdeckt HKLM, danach App-Pakete."""
    if os.name != "nt" or not _CLSID.fullmatch(str(clsid or "")):
        return "", ""
    import winreg
    for wurzel, zweig in ((winreg.HKEY_CURRENT_USER, "HKCU"), (winreg.HKEY_LOCAL_MACHINE, "HKLM")):
        for server in ("InprocServer32", "LocalServer32"):
            wert = _reg_wert(wurzel, rf"Software\Classes\CLSID\{clsid}\{server}")
            if wert:
                return programmpfad(wert) or _normieren(wert), f"COM-Eintrag {zweig} ({server})"
    # Klasse eines Windows-Dienstes: AppID → LocalService → Dienst-DLL bzw. Dienstprogramm.
    appid = _reg_wert(winreg.HKEY_LOCAL_MACHINE, rf"Software\Classes\CLSID\{clsid}", "AppID")
    dienst = _reg_wert(winreg.HKEY_LOCAL_MACHINE, rf"Software\Classes\AppID\{appid}", "LocalService") if appid else ""
    if dienst and re.fullmatch(r"[\w.\- ]{1,80}", dienst):
        bild = _reg_wert(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{dienst}", "ImagePath")
        return _dienst_dll(dienst) or programmpfad(bild), f"COM-Dienst {dienst} (HKLM AppID)"
    return _paket_com(clsid)


def aufgabe_ziel(aktion: dict) -> dict:
    """Aktion um "pfad" (ausgeführte Datei) und "beschreibung" (für Alarm und Bericht) ergänzt; {} ohne Aktion."""
    if aktion.get("art") == "programm":
        return {**aktion, "pfad": programmpfad(aktion["befehl"]), "beschreibung": aktion["befehl"][:300]}
    if aktion.get("art") == "com":
        pfad, wo = com_ziel(aktion["clsid"])
        return {**aktion, "pfad": pfad, "beschreibung": f"COM-Handler {aktion['clsid']} → {wo or 'nicht registriert'}"}
    return {}


def _aufgaben_xml(*args: str, timeout: int) -> str:
    try:
        r = subprocess.run([_system32("schtasks.exe"), "/query", *args, "/xml"], capture_output=True, text=True,
                           timeout=timeout, encoding=KONSOLE, errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


def aufgabe_aufloesen(name: str, timeout: int = 15) -> dict:
    """Was die geplante Aufgabe `name` (\\Ordner\\Name) ausführt – {} wenn es sie nicht (mehr) gibt."""
    name = str(name or "").strip()
    if not name.startswith("\\") or len(name) > 300:
        return {}
    return aufgabe_ziel(aufgabe_aktion_aus_xml(_aufgaben_xml("/tn", name, timeout=timeout)))


def aufgabe_aus_ereignis(ev) -> str:
    """Name der geplanten Aufgabe, die ein Ereignis meldet – "" bei anderen Ereignissen."""
    if ev is None:
        return ""
    if ev.aktion == "evtlog_aufgabe_angelegt":
        return str((ev.extra or {}).get("aufgabe") or "")
    if ev.aktion == "inventory_new_aufgabe" and str(ev.text).startswith(AUFGABE_TEXT):
        return str(ev.text)[len(AUFGABE_TEXT):].strip()
    return ""


def alle_aufgaben_aktionen(timeout: int = 60) -> dict[str, dict]:
    """Name → Aktion für alle Aufgaben aus einem einzigen schtasks-Aufruf."""
    text = _aufgaben_xml(timeout=timeout)
    marken = list(_XML_NAME.finditer(text))
    raus = {}
    for i, m in enumerate(marken):
        stueck = text[m.end():marken[i + 1].start() if i + 1 < len(marken) else len(text)]
        anfang, ende = stueck.find("<Task"), stueck.rfind("</Task>")
        if anfang >= 0 and ende > anfang:
            raus[m.group(1)] = aufgabe_aktion_aus_xml(stueck[anfang:ende + len("</Task>")])
    return raus


def aufgaben(timeout: int = 60) -> list[dict]:
    """Aktivierte geplante Aufgaben mit ihrem Programm. Spalten nach Position
    (die Überschriften sind übersetzt): 1 Name, 8 Programm, 11 Zustand, 14 Konto.
    COM-Handler-Aufgaben haben dort kein Programm – deren Datei kommt aus der Aufgaben-XML."""
    try:
        r = subprocess.run([_system32("schtasks.exe"), "/query", "/fo", "CSV", "/v", "/nh"], capture_output=True,
                           text=True, timeout=timeout, encoding=KONSOLE, errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return []
    raus, gesehen, aktionen = [], set(), None
    for z in csv.reader(io.StringIO(r.stdout)):
        if len(z) < 15 or not z[1].startswith("\\"):
            continue
        name, programm, zustand, konto = z[1], z[8], z[11], z[14]
        if (name, programm) in gesehen:
            continue
        gesehen.add((name, programm))
        pfad = programmpfad(programm) if re.search(_ENDUNG, programm, re.IGNORECASE) else ""
        if not pfad and programm.strip():
            if aktionen is None:
                aktionen = alle_aufgaben_aktionen(timeout)
            ziel = aufgabe_ziel(aktionen.get(name) or {})
            if ziel.get("art") == "com":
                pfad, programm = ziel["pfad"], ziel["beschreibung"]
            elif ziel.get("pfad"):                       # „Mehrere Aktionen“: die erste zählt
                pfad, programm = ziel["pfad"], f"{programm}: {ziel['beschreibung']}"
        raus.append(_eintrag("aufgabe", name, pfad, f"{zustand} · {konto} · {programm}"[:300]))
    return raus


def _treiberpfad(name: str) -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{name}") as k:
            return _normieren(str(winreg.QueryValueEx(k, "ImagePath")[0]))
    except OSError:
        return _normieren(rf"System32\drivers\{name}.sys")


def treiber() -> list[dict]:
    """Laufende Kernel- und Dateisystemtreiber laut Dienststeuerung. Die Liste
    der geladenen Module (EnumDeviceDrivers) liefert ohne Adminrechte keine
    Adressen mehr; die Dienststeuerung kennt die laufenden Treiber trotzdem."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes as w

    class Status(ctypes.Structure):
        _fields_ = [(n, w.DWORD) for n in ("typ", "zustand", "annahme", "exitcode", "dienst_exitcode",
                                           "pruefpunkt", "warten", "pid", "flags")]

    class Eintrag(ctypes.Structure):
        _fields_ = [("name", w.LPWSTR), ("anzeige", w.LPWSTR), ("status", Status)]

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.OpenSCManagerW.restype = ctypes.c_void_p
    adv.OpenSCManagerW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    adv.EnumServicesStatusExW.argtypes = [ctypes.c_void_p, ctypes.c_int, w.DWORD, w.DWORD, ctypes.c_void_p,
                                          w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD),
                                          ctypes.POINTER(w.DWORD), w.LPCWSTR]
    adv.CloseServiceHandle.argtypes = [ctypes.c_void_p]
    scm = adv.OpenSCManagerW(None, None, 0x0004)          # SC_MANAGER_ENUMERATE_SERVICE
    if not scm:
        return []
    raus = []
    try:
        noetig, anzahl, weiter = w.DWORD(), w.DWORD(), w.DWORD(0)
        # SC_ENUM_PROCESS_INFO, SERVICE_DRIVER (Kernel + Dateisystem), SERVICE_ACTIVE
        adv.EnumServicesStatusExW(scm, 0, 0x0B, 0x01, None, 0, ctypes.byref(noetig),
                                  ctypes.byref(anzahl), ctypes.byref(weiter), None)
        puffer = ctypes.create_string_buffer(noetig.value + 4096)
        weiter = w.DWORD(0)
        if not adv.EnumServicesStatusExW(scm, 0, 0x0B, 0x01, puffer, len(puffer), ctypes.byref(noetig),
                                         ctypes.byref(anzahl), ctypes.byref(weiter), None):
            return []
        liste = ctypes.cast(puffer, ctypes.POINTER(Eintrag))
        for i in range(anzahl.value):
            name = liste[i].name or ""
            pfad = _treiberpfad(name)
            raus.append(_eintrag("treiber", name, pfad, liste[i].anzeige or ""))
    finally:
        adv.CloseServiceHandle(scm)
    return raus


def _privat(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        return a.is_private or a.is_loopback or a.is_link_local or a.is_unspecified or a.is_multicast
    except ValueError:
        return True


def netz() -> list[dict]:
    raus: list[dict] = []
    try:
        import psutil
        verbindungen = psutil.net_connections(kind="inet")
    except Exception:
        verbindungen = []
    exes: dict[int, tuple[str, str]] = {}

    def prozess(pid: int) -> tuple[str, str]:
        if pid not in exes:
            try:
                p = psutil.Process(pid)
                exes[pid] = (p.name(), p.exe() or "")
            except Exception:
                exes[pid] = ("?", "")
        return exes[pid]

    ziele: dict[str, set[str]] = {}
    for c in verbindungen:
        if not c.pid:
            continue
        name, exe = prozess(c.pid)
        if c.status == "LISTEN" and c.laddr:
            raus.append(_eintrag("port", f"{c.laddr.ip}:{c.laddr.port}", exe, name))
        elif c.status == "ESTABLISHED" and c.raddr and not _privat(c.raddr.ip):
            ziele.setdefault(exe or name, set()).add(f"{c.raddr.ip}:{c.raddr.port}")
    for exe, adressen in ziele.items():
        raus.append(_eintrag("verbindung", os.path.basename(exe), exe,
                             f"{len(adressen)} Ziele: " + ", ".join(sorted(adressen)[:8])))
    raus += _hosts() + _dns() + _proxy()
    return raus


def _hosts() -> list[dict]:
    pfad = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\drivers\etc\hosts")
    raus = []
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            for zeile in f:
                zeile = zeile.split("#", 1)[0].strip()
                teile = zeile.split()
                if len(teile) >= 2:
                    for name in teile[1:]:
                        raus.append(_eintrag("hosts", name, "", teile[0]))
    except OSError:
        pass
    return raus


def _dns() -> list[dict]:
    try:
        import winreg
    except ImportError:
        return []
    raus = []
    basis = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, basis) as k:
            i = 0
            while True:
                try:
                    guid = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, guid) as s:
                        wert = str(winreg.QueryValueEx(s, "NameServer")[0] or "")
                except OSError:
                    continue
                if wert.strip():
                    raus.append(_eintrag("dns", guid, "", wert.strip()))
    except OSError:
        pass
    return raus


def _proxy() -> list[dict]:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as k:
            an = winreg.QueryValueEx(k, "ProxyEnable")[0]
            server = str(winreg.QueryValueEx(k, "ProxyServer")[0]) if an else ""
    except OSError:
        return []
    return [_eintrag("proxy", "Proxy", "", server)] if an else []


SAMMLER = [("Autostart", autostart), ("Dienste", dienste), ("Aufgaben", aufgaben),
           ("Treiber", treiber), ("Netz", netz)]


# ---------------------------------------------------------------------------
# Signatur und Ampel
# ---------------------------------------------------------------------------

def _nutzerort(pfad: str) -> bool:
    low = pfad.lower()
    return any(t in low for t in ("\\users\\", "\\programdata\\", "\\temp\\", "\\tmp\\"))


def ampel(e: dict) -> tuple[str, str]:
    """(Farbe, Gründe) für einen Eintrag mit status/neu – Punkte aller zutreffenden Gründe (PUNKTE)."""
    art, pfad, status, neu = e["art"], e.get("pfad", ""), e.get("status", ""), e.get("neu", 0)
    if art == "hosts":
        ziel = e.get("detail", "")
        if not _privat(ziel):
            return ROT, PUNKTE["hosts"][1]
        if ziel in ("0.0.0.0", "127.0.0.1", "::1") and e["name"].lower() != "localhost":
            return GELB, PUNKTE["netzeinstellung"][1]
        return GRUEN, "lokaler Eintrag"
    if art in ("dns", "proxy"):
        return GELB, PUNKTE["netzeinstellung"][1]
    if not pfad:
        return GRUEN, "kein Programmpfad (z. B. COM-Handler)"
    gruende: list[str] = []
    if e.get("liste") in PUNKTE:                       # treiberliste.abgleichen
        gruende.append(e["liste"])
    endung = os.path.splitext(pfad)[1].lower()
    nutzerort = _nutzerort(pfad)
    if status == "fehlt":
        # Im Nutzerordner könnte jeder die fehlende Datei nachlegen, die dann von selbst startet.
        # Anderswo ist es ein verwaister Eintrag, meist ein Überbleibsel einer Deinstallation.
        gruende.append("fehlt_nutzer" if nutzerort else "fehlt")
    elif status == "Netzwerkpfad":                     # Autostart von einem fremden Rechner: auffällig
        gruende.append("netzwerk")
    elif endung in (".lnk", ".url"):                   # Ziel ließ sich nicht lesen
        gruende.append("lnk")
    else:
        if status in ("HashMismatch", "NotTrusted"):
            gruende.append("signatur")
            from .herkunft import ist_systemort
            if not neu and ist_systemort(pfad):        # nur einordnen, nicht freisprechen: bleibt mindestens gelb
                gruende.append("systemort")
        elif status != "Valid":
            gruende.append("unsigniert")
        if status != "HashMismatch":
            from .herkunft import eigene_bestaetigt
            if eigene_bestaetigt(pfad):
                gruende.append("eigen")
        if nutzerort:
            gruende.append("nutzerort")
        if endung in _SKRIPT:                          # Skripte haben meist kein Signaturformat
            gruende.append("skript")
    if neu:
        gruende.append("neu")
    punkte = sum(PUNKTE[g][0] for g in gruende)
    if not gruende or punkte < GELB_AB:
        return GRUEN, "gültig signiert, Datei vorhanden, nicht neu" if not gruende else             " · ".join(PUNKTE[g][1] for g in gruende)
    farbe = ROT if punkte >= ROT_AB else GELB
    return farbe, " · ".join(PUNKTE[g][1] for g in gruende) + f" ({punkte} Punkte)"


def sammeln(signatur, melden=None) -> tuple[list[dict], list[str]]:
    """Alle Sammler; `signatur(pfad) -> (status, signierer)`. Rückgabe: (Einträge, Fehler)."""
    raus, fehler = [], []
    for label, fn in SAMMLER:
        if melden:
            melden(label)
        try:
            eintraege = fn()
        except Exception as exc:
            fehler.append(f"{label}: {exc!r}"[:200])
            continue
        for e in eintraege:
            if e["pfad"]:
                if str(e["pfad"]).replace("/", "\\").startswith("\\\\"):
                    e["status"], e["signierer"] = "Netzwerkpfad", ""     # nicht anfassen (NTLM)
                elif os.path.exists(e["pfad"]):
                    e["status"], e["signierer"] = signatur(e["pfad"])
                else:
                    e["status"], e["signierer"] = "fehlt", ""
            else:
                e["status"], e["signierer"] = "", ""
        raus += eintraege
    try:
        from . import treiberliste
        fehler += treiberliste.abgleichen(raus)
    except Exception as exc:
        fehler.append(f"Treiberliste: {exc!r}"[:200])
    return raus, fehler
