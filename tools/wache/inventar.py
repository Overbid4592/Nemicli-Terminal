"""Systeminventar: der Ist-Zustand des Rechners, einmal beim Start und dann alle
paar Stunden.

Ohne diesen Scan lernt die Wache nur, was zufällig während ihrer Laufzeit
passiert – ein Prozess, der seit dem Boot läuft, bliebe für immer „unbekannt“.
Der Scan gibt jedem laufenden Prozess sofort ein Profil (Baseline ab Sekunde
eins) und merkt sich Dienste, Autostart, Aufgaben, Software, Ports. Jeder
spätere Scan vergleicht: was ist neu? Ein neuer Autostart-Eintrag oder Dienst
ist genau das Muster, mit dem sich Schadsoftware einnistet.

Beim ersten Scan ist alles neu – deshalb meldet er nur eine Zusammenfassung,
keine 700 Einzel-Ereignisse.

Dienstnamen sind nicht stabil: Windows hängt an Benutzer-Dienste die LUID der
Sitzung an (CDPUserSvc_f69e08b). Ohne Normalisierung wären das bei JEDER
Anmeldung zwei Dutzend „neue Dienste“.
"""

from __future__ import annotations

import csv
import hashlib
import io
import locale
import os
import re
import subprocess
import time

import psutil

from .ereignisse import SYSTEM, Ereignis, Schwere

try:
    import winreg
except ImportError:                       # pragma: no cover
    winreg = None

def _system32(name: str) -> str:
    """Systemprogramm mit vollem Pfad: sonst suchte Windows zuerst im (beschreibbaren) Arbeitsordner."""
    import os
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", name)


# Konsolenprogramme wie schtasks schreiben in der OEM-Codepage, nicht in der von Python angenommenen ANSI-Codepage.
KONSOLE = "oem" if os.name == "nt" else None

_AUTOSTART = [
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\RunOnce"),
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"),
]
_UNINSTALL = [
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
]

PROZESS, AUTOSTART, DIENST, SOFTWARE, AUFGABE, PORT, SCHNITTSTELLE, NUTZER = (
    "prozess", "autostart", "dienst", "software", "aufgabe", "port", "schnittstelle", "nutzer")

_SITZUNG = re.compile(r"_[0-9a-f]{5,}$", re.IGNORECASE)


def dienstname(name: str) -> str:
    """Sitzungs-Anhang abschneiden – nur den langen Hex-Teil, `_1` bleibt."""
    return _SITZUNG.sub("", name or "")


def eintrag_id(art: str, identitaet: str) -> str:
    return hashlib.sha1(f"{art}::{identitaet.lower()}".encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:16]


class Eintrag:
    __slots__ = ("art", "name", "detail", "extra")

    def __init__(self, art: str, name: str, detail: str = "", **extra):
        self.art, self.name, self.detail, self.extra = art, name, detail, extra

    @property
    def id(self) -> str:
        if self.extra.get("kennung"):                  # Schutzlage: eigene, von der Anzeige unabhängige Kennung
            return eintrag_id(self.art, str(self.extra["kennung"]))
        name = dienstname(self.name) if self.art == DIENST else self.name
        return eintrag_id(self.art, f"{name}|{self.detail}")


def bereich(art: str, name: str) -> str:
    """Der getrennt lesbare Teil, aus dem ein Eintrag stammt. Meist die Art; Schalter und Konten der Schutzlage
    kommen aus mehreren Quellen, die einzeln scheitern können."""
    if art == "schutz":
        if name.startswith(("Virenschutz", "Firewall-Produkt")):
            return "schutz:programme"
        if name.startswith("Firewall "):
            return "schutz:firewall"
        return "schutz:netz" if name.startswith("Netzwerk-Typ ") else "schutz:schalter"
    if art == "konto":
        return "konto:admins" if name.startswith("Administrator ") else "konto:konten"
    return art


def _aufgabe_kennung(name: str) -> str:
    """Kennung einer Aufgabe mit Umlauten wie in älteren Beständen, die ihren Namen in der ANSI-Codepage lasen –
    sonst gälte sie einmal als neu."""
    try:
        return name.encode(KONSOLE or "utf-8", "replace").decode(locale.getpreferredencoding(False), "replace") + "|"
    except LookupError:
        return name + "|"


def _reg(key, name: str) -> str:
    try:
        wert, _ = winreg.QueryValueEx(key, name)
        return str(wert) if wert is not None else ""
    except (FileNotFoundError, OSError):
        return ""


class Inventar:
    def __init__(self, mit_aufgaben: bool = True):
        self.mit_aufgaben = mit_aufgaben
        self.letzter_scan = 0.0
        self.dauer = 0.0
        self.zaehlung: dict[str, int] = {}
        self.fehler: list[str] = []
        self.gescheitert: set[str] = set()       # nicht (ganz) gelesene Bereiche: Fehlendes gilt dort nicht als weg

    def scan(self) -> list[Eintrag]:
        start = time.perf_counter()
        self.fehler, self.gescheitert = [], set()
        out: list[Eintrag] = []
        teile = [("Prozesse", self.prozesse, PROZESS), ("Autostart", self.autostart, AUTOSTART),
                 ("Dienste", self.dienste, DIENST), ("Software", self.software, SOFTWARE),
                 ("Ports", self.ports, PORT), ("Schnittstellen", self.schnittstellen, SCHNITTSTELLE),
                 ("Nutzer", self.nutzer, NUTZER)]
        if self.mit_aufgaben:
            teile.append(("Aufgaben", self.aufgaben, AUFGABE))
        teile.append(("Schutzlage", self.schutzlage, ""))
        for label, fn, art in teile:
            try:
                out.extend(fn())
            except Exception as exc:
                self.fehler.append(f"{label}: {exc!r}")
                if art:
                    self.gescheitert.add(art)
                else:
                    from .schutzlage import BEREICHE
                    self.gescheitert |= BEREICHE
        self.letzter_scan = time.time()
        self.dauer = time.perf_counter() - start
        self.zaehlung = {}
        for e in out:
            self.zaehlung[e.art] = self.zaehlung.get(e.art, 0) + 1
        return out

    def schutzlage(self) -> list[Eintrag]:
        """Firewall, Schalter, Zertifikate, Konten, Freigaben, Geräte, Erweiterungen, UDP (schutzlage.py)."""
        from . import schutzlage
        return schutzlage.scan(self.fehler, self.gescheitert)

    @staticmethod
    def nur_schutzlage(fehler: list[str], gescheitert: set[str] | None = None) -> list[Eintrag]:
        """Nur die Schutzlage – nach einer Firewall- oder Geräte-Meldung, ohne den ganzen Scan."""
        from . import schutzlage
        return schutzlage.scan(fehler, gescheitert)

    def prozesse(self) -> list[Eintrag]:
        out = []
        attrs =["pid", "ppid", "name", "username", "exe", "cmdline", "memory_info"]
        for p in psutil.process_iter(attrs, ad_value=None):
            try:
                i = p.info
                if not i.get("name"):
                    continue
                eltern = ""
                try:
                    if i.get("ppid"):
                        eltern = psutil.Process(i["ppid"]).name()
                except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
                    pass
                cmd = i.get("cmdline") or []
                mem = i.get("memory_info")
                out.append(Eintrag(PROZESS, i["name"], i.get("exe") or "", pid=i.get("pid"),
                                   eltern=eltern, nutzer=i.get("username") or "",
                                   cmdline=" ".join(cmd) if isinstance(cmd, list) else "",
                                   mem_mb=round(mem.rss / 1_048_576, 1) if mem else 0.0))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return out

    def autostart(self) -> list[Eintrag]:
        out = []
        if winreg is not None:
            wurzeln = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
            for wurzel, sub in _AUTOSTART:
                try:
                    with winreg.OpenKey(wurzeln[wurzel], sub) as k:
                        i = 0
                        while True:
                            try:
                                name, wert, _ = winreg.EnumValue(k, i)
                            except OSError:
                                break
                            i += 1
                            out.append(Eintrag(AUTOSTART, name, str(wert),
                                               quelle=f"{wurzel}\\{sub}", herkunft="registry"))
                except FileNotFoundError:
                    continue
                except PermissionError:
                    self.fehler.append(f"Autostart {wurzel}\\{sub}: kein Zugriff")
                    self.gescheitert.add(AUTOSTART)
            out += self._besondere_autostarts(wurzeln)
        ordner = []
        for var in ("APPDATA", "PROGRAMDATA"):
            basis = os.environ.get(var)
            if basis:
                ordner.append(os.path.join(basis, r"Microsoft\Windows\Start Menu\Programs\Startup"))
        for o in ordner:
            if not os.path.isdir(o):
                continue
            try:
                for e in os.scandir(o):
                    if e.is_file():
                        # Kennung bleibt der Pfad der Datei; bei einer Verknüpfung zählt fürs Prüfen ihr Ziel.
                        extra = {}
                        if e.name.lower().endswith(".lnk"):
                            from .verknuepfung import lesen
                            v = lesen(e.path)
                            if v:
                                extra = {"ziel": v["ziel"], "argumente": v["argumente"][:300]}
                        out.append(Eintrag(AUTOSTART, e.name, e.path, quelle=o, herkunft="ordner", **extra))
            except OSError:
                continue
        return out

    def _besondere_autostarts(self, wurzeln: dict) -> list[Eintrag]:
        """Weitere Orte, an denen Windows beim Anmelden etwas startet (nur lesen; Vorbild: Velociraptor
        Windows.Sys.StartupItems/Persistence, osquery autoexec). Gemeldet wird nur, was vom Windows-
        Normalzustand abweicht – Shell = explorer.exe, Userinit = userinit.exe sind kein Fund."""
        out = []

        def wert(wurzel, sub, name):
            try:
                with winreg.OpenKey(wurzeln[wurzel], sub) as k:
                    return str(winreg.QueryValueEx(k, name)[0] or "").strip()
            except OSError:
                return ""

        winlogon = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"
        for wurzel in ("HKLM", "HKCU"):
            shell = wert(wurzel, winlogon, "Shell")
            if shell and shell.lower() not in ("explorer.exe", r"c:\windows\explorer.exe"):
                out.append(Eintrag(AUTOSTART, "Winlogon Shell", shell, quelle=f"{wurzel}\\{winlogon}",
                                   herkunft="registry"))
            userinit = wert(wurzel, winlogon, "Userinit")
            teile = [t.strip().lower() for t in userinit.split(",") if t.strip()]
            if teile and any(not t.endswith("\\userinit.exe") for t in teile):
                out.append(Eintrag(AUTOSTART, "Winlogon Userinit", userinit, quelle=f"{wurzel}\\{winlogon}",
                                   herkunft="registry"))
        windows = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows"
        for sub in (windows, r"SOFTWARE\WOW6432Node\Microsoft\Windows NT\CurrentVersion\Windows"):
            dlls = wert("HKLM", sub, "AppInit_DLLs")
            if dlls:
                out.append(Eintrag(AUTOSTART, "AppInit_DLLs", dlls, quelle=f"HKLM\\{sub}", herkunft="registry"))
        anmeldeskript = wert("HKCU", "Environment", "UserInitMprLogonScript")
        if anmeldeskript:
            out.append(Eintrag(AUTOSTART, "Anmeldeskript", anmeldeskript, quelle=r"HKCU\Environment",
                               herkunft="registry"))
        for wurzel in ("HKCU", "HKLM"):                    # von Richtlinien gesetzte Run-Einträge
            sub = r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer\Run"
            try:
                with winreg.OpenKey(wurzeln[wurzel], sub) as k:
                    i = 0
                    while True:
                        try:
                            name, w, _ = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        i += 1
                        out.append(Eintrag(AUTOSTART, name, str(w), quelle=f"{wurzel}\\{sub}", herkunft="registry"))
            except OSError:
                pass
        ifeo = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options"
        try:                                               # „Debugger“ startet ein anderes Programm statt des echten
            with winreg.OpenKey(wurzeln["HKLM"], ifeo) as k:
                i = 0
                while True:
                    try:
                        prog = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    i += 1
                    dbg = wert("HKLM", f"{ifeo}\\{prog}", "Debugger")
                    if dbg:
                        out.append(Eintrag(AUTOSTART, f"IFEO {prog}", dbg, quelle=f"HKLM\\{ifeo}\\{prog}",
                                           herkunft="registry"))
        except OSError:
            pass
        return out

    def dienste(self) -> list[Eintrag]:
        out = []
        if not hasattr(psutil, "win_service_iter"):
            return out
        for s in psutil.win_service_iter():
            try:
                i = s.as_dict()
                out.append(Eintrag(DIENST, i.get("name", ""), i.get("binpath", "") or "",
                                   anzeige=i.get("display_name", ""), status=i.get("status", ""),
                                   start=i.get("start_type", ""), nutzer=i.get("username", "")))
            except Exception:
                continue
        return out

    def software(self) -> list[Eintrag]:
        out = []
        if winreg is None:
            return out
        wurzeln = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
        gesehen: set[str] = set()
        for wurzel, sub in _UNINSTALL:
            try:
                with winreg.OpenKey(wurzeln[wurzel], sub) as k:
                    n = winreg.QueryInfoKey(k)[0]
                    for i in range(n):
                        try:
                            kind = winreg.EnumKey(k, i)
                            with winreg.OpenKey(k, kind) as c:
                                name = _reg(c, "DisplayName")
                                if not name or name in gesehen:
                                    continue
                                gesehen.add(name)
                                out.append(Eintrag(SOFTWARE, name, _reg(c, "InstallLocation"),
                                                   version=_reg(c, "DisplayVersion"),
                                                   hersteller=_reg(c, "Publisher")))
                        except OSError:
                            continue
            except FileNotFoundError:
                continue
            except PermissionError:
                self.fehler.append(f"Software {wurzel}: kein Zugriff")
                self.gescheitert.add(SOFTWARE)
        return out

    def aufgaben(self, timeout: int = 25) -> list[Eintrag]:
        out = []
        try:
            r = subprocess.run([_system32("schtasks.exe"), "/query", "/fo", "CSV", "/nh"], capture_output=True,
                               text=True, timeout=timeout, encoding=KONSOLE, errors="replace",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
            self.fehler.append(f"Aufgaben: {exc!r}")
            self.gescheitert.add(AUFGABE)
            return out
        if r.returncode != 0:
            self.fehler.append(f"Aufgaben: schtasks endete mit {r.returncode}")
            self.gescheitert.add(AUFGABE)
            return out
        for zeile in csv.reader(io.StringIO(r.stdout)):
            if len(zeile) < 3:
                continue
            name = zeile[0].strip('"').strip()
            if not name or name.lower() == "taskname":
                continue
            extra = {} if name.isascii() else {"kennung": _aufgabe_kennung(name)}
            out.append(Eintrag(AUFGABE, name, "", naechster=zeile[1].strip('"'),
                               status=zeile[2].strip('"'), **extra))
        return out

    def ports(self) -> list[Eintrag]:
        out = []
        try:
            conns = psutil.net_connections(kind="inet")
        except (psutil.AccessDenied, PermissionError):
            self.fehler.append("Ports: kein Zugriff")
            self.gescheitert.add(PORT)
            return out
        for c in conns:
            if c.status != "LISTEN" or not c.laddr:
                continue
            name, exe = "", ""
            if c.pid:
                try:
                    p = psutil.Process(c.pid)
                    name = p.name()
                    try:                  # Pfad mit, damit ein neuer Listener prüfbar ist
                        exe = p.exe() or ""
                    except (psutil.AccessDenied, OSError):
                        pass
                except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
                    pass
            out.append(Eintrag(PORT, f"{c.laddr.ip}:{c.laddr.port}", name, port=c.laddr.port,
                               pid=c.pid or 0, exe=exe,
                               protokoll="TCP" if c.type == 1 else "UDP"))
        return out

    def schnittstellen(self) -> list[Eintrag]:
        out = []
        try:
            adressen = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
        except Exception:
            self.gescheitert.add(SCHNITTSTELLE)
            return out
        for name, addrs in adressen.items():
            ips = [a.address for a in addrs if a.address.count(".") == 3]
            st = stats.get(name)
            out.append(Eintrag(SCHNITTSTELLE, name, ", ".join(ips), an=bool(st.isup) if st else False))
        return out

    def nutzer(self) -> list[Eintrag]:
        out = []
        try:
            for u in psutil.users():
                out.append(Eintrag(NUTZER, u.name, u.terminal or "", host=u.host or ""))
        except Exception:
            self.gescheitert.add(NUTZER)
        return out


_SCHWERE = {AUTOSTART: Schwere.HOCH, DIENST: Schwere.MITTEL, AUFGABE: Schwere.MITTEL,
            SOFTWARE: Schwere.NIEDRIG, PORT: Schwere.NIEDRIG, PROZESS: Schwere.INFO,
            SCHNITTSTELLE: Schwere.NIEDRIG, NUTZER: Schwere.MITTEL}
_LABEL = {AUTOSTART: "Neuer Autostart-Eintrag", DIENST: "Neuer Dienst",
          AUFGABE: "Neue geplante Aufgabe", SOFTWARE: "Neu installierte Software",
          PORT: "Neuer offener Port", PROZESS: "Neuer Prozess im Inventar",
          SCHNITTSTELLE: "Neue Netzwerkschnittstelle", NUTZER: "Neue Benutzersitzung"}


_STUFE = {"hoch": Schwere.HOCH, "mittel": Schwere.MITTEL}
_LABEL_SCHUTZLAGE = {"schutz": "Schutzlage", "firewall": "Neue Firewall-Freigabe nach innen",
                     "zertifikat": "Neues Stammzertifikat", "konto": "Konto", "freigabe": "Neue Netzwerkfreigabe",
                     "geraet": "Neues USB-Gerät", "erweiterung": "Neue Browser-Erweiterung",
                     "udp": "Neuer UDP-Port für alle Netze"}


def neue_als_ereignisse(eintraege: list[Eintrag], bekannt: set[str],
                        arten: set[str] | None = None, weg: set[str] | None = None,
                        ohne_stand: set[str] | None = None) -> list[Ereignis]:
    """Nur NEUE Funde werden Ereignisse (der erste Scan meldet nur eine Zusammenfassung).

    `weg`: bekannte Einträge, die zuletzt fehlten. Kehrt ein unsicherer oder hoch gewichteter Zustand der
    Schutzlage zurück (Firewall wieder aus, wieder Adminrechte), wird er erneut gemeldet. UDP-Ports nicht: Sie
    kommen und gehen mit ihrem Programm.

    `ohne_stand`: Bereiche, die bisher nie lesbar waren. Sie nehmen wie eine neue Art erst den Ausgangsstand auf.

    `arten`: schon einmal inventarisierte Arten. Eine Art, die zum ersten Mal dabei ist, nimmt nur ihren
    Ausgangsstand auf – gemeldet wird daraus nur ein unsicherer Zustand der Schutzlage (extra gut=False)."""
    from .systemstand import programmpfad
    out = []
    weg = weg or set()
    for e in eintraege:
        if e.id in bekannt and not (e.id in weg and "stufe" in e.extra and (
                not e.extra.get("gut", True) or (e.extra["stufe"] == "hoch" and e.art != "udp"))):
            continue
        if arten is not None and e.art not in arten and e.extra.get("gut", True):
            continue
        if ohne_stand and bereich(e.art, e.name) in ohne_stand and e.extra.get("gut", True):
            continue
        extra = {"art": e.art, **{k: v for k, v in e.extra.items() if isinstance(v, (str, int, float, bool))}}
        if "stufe" in e.extra:                            # Schutzlage: Gewicht und Text aus schutzlage.py
            unsicher = not e.extra.get("gut", True)
            extra.update(name=e.name, detail=e.detail)
            out.append(Ereignis(
                SYSTEM, f"inventory_new_{e.art}",
                f"{'Unsicher' if unsicher else _LABEL_SCHUTZLAGE.get(e.art, 'Neuer Eintrag')}: {e.name}"
                + (f" ({e.detail})" if e.detail else ""),
                schwere=_STUFE.get(str(e.extra.get("stufe")), Schwere.INFO),
                prozess=os.path.basename(str(e.extra.get("exe") or "")), exe=str(e.extra.get("exe") or ""),
                extra=extra))
            continue
        if e.art in (AUTOSTART, DIENST):
            # Autostart und Dienst tragen eine Befehlszeile ("…\x.exe" --flag, svchost.exe -k …). Signatur und
            # Vollscan brauchen die Datei selbst – mit der ganzen Zeile meldeten sie „Datei nicht mehr vorhanden“.
            extra["befehl"] = e.detail
            if e.extra.get("herkunft") == "ordner":       # Datei im Autostart-Ordner, keine Befehlszeile
                exe = str(e.extra.get("ziel") or e.detail)
            else:
                exe = programmpfad(e.detail) or e.detail
        elif e.art == PROZESS:
            exe = e.detail
        elif e.art == AUFGABE:
            from .systemstand import aufgabe_aufloesen
            ziel = aufgabe_aufloesen(e.name)
            exe = ziel.get("pfad", "")
            if ziel:
                extra["aktion"] = ziel["beschreibung"]
        else:
            # Ports tragen den Pfad in extra["exe"] – sonst stünde beim Alarm
            # „Neuer offener Port“ nur eine Portnummer ohne prüfbares Programm.
            exe = str(e.extra.get("exe") or "") if e.art == PORT else ""
        out.append(Ereignis(
            SYSTEM, f"inventory_new_{e.art}", f"{_LABEL.get(e.art, 'Neuer Eintrag')}: {e.name}"
            + (f" ({e.detail})" if e.detail else ""),
            schwere=_SCHWERE.get(e.art, Schwere.NIEDRIG),
            prozess=e.name if e.art == PROZESS else (e.detail if e.art == PORT else ""),
            exe=exe, extra=extra))
    return out
