"""Schnellscan: die Orte, an denen sich Schadcode festsetzt – in wenigen Minuten statt Stunden.

  1. laufende Programme: Pfad und Signatur
  2. Systemstand wie Stufe 3 des Vollscans: Autostart, Dienste, Aufgaben, Treiber, Netz
  3. Startbares in Temp, Downloads und den Autostart-Ordnern: Signatur, neu seit dem letzten Vollscan
Der Systemstand wird mit seiner Ampel bewertet. Programme und Dateien liegen fast immer im Benutzerordner, oft
unsigniert und harmlos – für sie zählt, was der Vollscan noch nicht kennt (`ampel`). Rote Funde aus 1 und 2 werden
Alarme wie beim Vollscan (einmal je Fund); die Dateien aus 3 stehen nur im Ergebnis.

Eigener Prozess (`--schnellscan`) im Hintergrundmodus von Windows, nur lesend. Die Datenbank des Vollscans wird
nur gelesen; sein Ausgangsstand bleibt, wie er ist. Am Ende steht ein Bericht in Berichte/Schnellscan_….md.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import BERICHTE, ORDNER, ordner_anlegen

STAND = ORDNER / "schnellscan.json"
STOPP = ORDNER / "schnellscan_stopp"
MAX_DATEIEN = 5000
MAX_FUNDE = 40
_ART_NAME = {"prozess": "Laufendes Programm", "datei": "Datei"}
# Was sich per Doppelklick oder von selbst starten lässt; Bibliotheken (dll, pyd, py) lädt nur ein Programm.
STARTBAR = {".exe", ".scr", ".com", ".cpl", ".msi", ".msp", ".msix", ".appx", ".msixbundle", ".appxbundle",
            ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".hta", ".ps1", ".jar"}
_UNTRAUT = ("HashMismatch", "NotTrusted")
_KERN_PROZESSE = {"System", "Registry", "MemCompression", "Secure System", "System Idle Process"}   # ohne Programmdatei


def stand_lesen() -> dict:
    try:
        d = json.loads(STAND.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _stand_schreiben(z: dict) -> None:
    tmp = STAND.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(z), encoding="utf-8")
        for versuch in range(5):
            try:
                os.replace(tmp, STAND)
                return
            except PermissionError:
                time.sleep(0.05 * (versuch + 1))
    except OSError:
        pass
    tmp.unlink(missing_ok=True)


def laeuft() -> dict | None:
    z = stand_lesen()
    pid = int(z.get("pid") or 0)
    if not pid or z.get("phase") in ("fertig", "abgebrochen", "fehler"):
        return None
    try:
        import psutil
        p = psutil.Process(pid)
        if z.get("start") and p.create_time() > float(z["start"]) + 2.0:      # PID neu vergeben
            return None
        name = p.name().lower()
        if p.is_running() and ("python" in name or "nemicli" in name):
            return z
    except Exception:
        pass
    return None


def orte() -> list[Path]:
    """Temp, Downloads und die beiden Autostart-Ordner – soweit vorhanden."""
    kandidaten = [os.environ.get("TEMP", ""), str(Path.home() / "Downloads")]
    if os.environ.get("APPDATA"):
        kandidaten.append(os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup"))
    if os.environ.get("ProgramData"):
        kandidaten.append(os.path.join(os.environ["ProgramData"], r"Microsoft\Windows\Start Menu\Programs\StartUp"))
    raus = []
    for k in kandidaten:
        if k and os.path.isdir(k) and Path(k) not in raus:
            raus.append(Path(k))
    return raus


# ---------------------------------------------------------------------------
# Der Lauf
# ---------------------------------------------------------------------------

class Lauf:
    def __init__(self, signatur=None, baseline=None):
        from . import herkunft
        self._sig_cache: dict[str, tuple[str, str]] = {}
        self._signatur_fn = signatur or (lambda p: _sig(herkunft.signatur(p)))
        self._baseline = baseline
        self.z: dict = {}
        self._zuletzt = 0.0

    def signatur(self, pfad: str) -> tuple[str, str]:
        k = os.path.normcase(pfad)
        if k not in self._sig_cache:
            self._sig_cache[k] = self._signatur_fn(pfad)
        return self._sig_cache[k]

    def _melden(self, sofort: bool = False, **felder) -> None:
        self.z.update(felder)
        if sofort or time.time() - self._zuletzt > 1:
            self._zuletzt = time.time()
            _stand_schreiben(self.z)

    def _stopp(self) -> bool:
        return STOPP.exists()

    def starten(self) -> int:
        from . import systemstand as SS
        self.z = {"pid": os.getpid(), "start": time.time(), "phase": "prozesse", "teil": "", "schritt": 1,
                  "geprueft": 0}
        self._melden(sofort=True)
        prozesse = self.prozesse()
        if self._stopp():
            return self._abbruch()
        self._melden(sofort=True, phase="system", schritt=2)
        system, fehler = SS.sammeln(self.signatur, lambda t: self._melden(sofort=True, teil=t))
        if self._stopp():
            return self._abbruch()
        self._melden(sofort=True, phase="dateien", schritt=3, teil="", geprueft=len(prozesse) + len(system))
        dateien = self.dateien()
        if dateien is None:
            return self._abbruch()
        bekannt = _system_bekannt()
        for e in system:
            e["neu"] = 1 if bekannt is not None and _schluessel(e) not in bekannt else 0
            e["ampel"], e["grund"] = SS.ampel(e)
        for e in prozesse + dateien:
            e["ampel"], e["grund"] = ampel(e)
        alarme = 0
        try:
            from . import vollscan, zugang
            alarme = vollscan.funde_als_alarme(zugang.speicher(), prozesse + system, scan="Schnellscan")
        except Exception as exc:
            fehler.append(f"Funde als Alarme: {exc!r}"[:200])
        e = ergebnis(prozesse, system, dateien, alarme, fehler)
        try:
            pfad = str(bericht_schreiben(self.z["start"], time.time(), e))
        except OSError:
            pfad = ""
        self._melden(sofort=True, phase="fertig", ende=time.time(), ergebnis=e, bericht=pfad,
                     geprueft=e["prozesse"] + e["system"] + e["dateien"])
        return 0

    def _abbruch(self) -> int:
        self._melden(sofort=True, phase="abgebrochen", ende=time.time())
        return 2

    def prozesse(self) -> list[dict]:
        from .systemstand import _eintrag
        try:
            import psutil
        except ImportError:
            return []
        gesehen, raus = set(), []
        for p in psutil.process_iter(["name", "exe"]):
            exe = p.info.get("exe") or ""
            if not exe or os.path.normcase(exe) in gesehen or (p.info.get("name") or "") in _KERN_PROZESSE:
                continue
            gesehen.add(os.path.normcase(exe))
            e = _eintrag("prozess", p.info.get("name") or os.path.basename(exe), exe)
            e["status"], e["signierer"] = self.signatur(exe) if os.path.exists(exe) else ("fehlt", "")
            e["neu"] = self._neu(exe)
            raus.append(e)
            self._melden(teil=f"{len(raus)} Programme", geprueft=len(raus))
        return raus

    def dateien(self) -> list[dict] | None:
        """Code-Dateien an den heißen Orten; None, wenn angehalten."""
        from .systemstand import _eintrag
        from .vollscan import SIGNATUR_ENDUNGEN
        raus = []
        basis = int(self.z.get("geprueft") or 0)
        for ort in orte():
            self._melden(teil=str(ort))
            for wurzel, ordner, namen in os.walk(ort, followlinks=False):
                ordner[:] = [n for n in ordner if not os.path.islink(os.path.join(wurzel, n))]
                for n in namen:
                    endung = os.path.splitext(n)[1].lower()
                    if endung not in STARTBAR:
                        continue
                    pfad = os.path.join(wurzel, n)
                    e = _eintrag("datei", n, pfad)
                    e["status"], e["signierer"] = (self.signatur(pfad) if endung in SIGNATUR_ENDUNGEN
                                                   else ("Skript", ""))
                    e["neu"] = self._neu(pfad)
                    raus.append(e)
                    if len(raus) % 50 == 0:
                        if self._stopp():
                            return None
                        self._melden(teil=f"{ort.name}: {len(raus)} Dateien", geprueft=basis + len(raus))
                    if len(raus) >= MAX_DATEIEN:
                        return raus
        return raus

    def _neu(self, pfad: str) -> int:
        """1, wenn der letzte Vollscan die Datei nicht kennt – ohne Vollscan ist alles unbekannt."""
        if self._baseline is None or not self._baseline.lauf:
            return 1
        try:
            return int(self._baseline.datei(pfad)[1])
        except Exception:
            return 1


def ampel(e: dict) -> tuple[str, str]:
    """Ampel für laufende Programme und Dateien: Unsigniertes, das der Vollscan schon kennt, ist der Normalfall."""
    from .systemstand import GELB, GRUEN, ROT
    status, pfad = e.get("status", ""), os.path.normcase(e.get("pfad") or "")
    if status in _UNTRAUT:
        return ROT, "Signatur passt nicht zum Inhalt oder ist nicht vertrauenswürdig"
    if status == "Valid":
        return GRUEN, "gültig signiert"
    if e["art"] == "prozess" and any(pfad.startswith(os.path.normcase(str(o)) + os.sep) for o in orte()):
        return ROT, "läuft unsigniert aus Temp, Downloads oder einem Autostart-Ordner"
    if e.get("neu"):
        return GELB, "nicht gültig signiert · neu seit dem letzten Vollscan"
    return GRUEN, "nicht signiert, aber dem Vollscan bekannt"


def _sig(s: dict) -> tuple[str, str]:
    return str(s.get("status") or "unbekannt"), str(s.get("signierer") or "")


def _schluessel(e: dict) -> tuple:
    from .vollscan import system_schluessel
    return system_schluessel(e["art"], e["name"], e.get("pfad") or "")


def _system_bekannt() -> set | None:
    """Systemstand des letzten Vollscans (nur lesend) – ohne ihn ist nichts „neu“."""
    import sqlite3
    from .vollscan import DB, system_schluessel
    if not DB.exists():
        return None
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        try:
            lauf = c.execute("SELECT MAX(lauf) FROM system").fetchone()[0]
            if not lauf:
                return None
            return {system_schluessel(a, n, p) for a, n, p in
                    c.execute("SELECT art, name, pfad FROM system WHERE lauf=?", (lauf,))}
        finally:
            c.close()
    except sqlite3.Error:
        return None


def ergebnis(prozesse: list[dict], system: list[dict], dateien: list[dict], alarme: int,
             fehler: list[str]) -> dict:
    from .systemstand import GELB, ROT
    alle = prozesse + system + dateien
    funde = sorted((e for e in alle if e.get("ampel") in (ROT, GELB)),
                   key=lambda e: (e["ampel"] != ROT, e["art"] == "datei", e["name"].lower()))
    return {
        "prozesse": len(prozesse), "system": len(system), "dateien": len(dateien),
        "rot": sum(e.get("ampel") == ROT for e in alle), "gelb": sum(e.get("ampel") == GELB for e in alle),
        "alarme": alarme, "fehler": fehler[:5],
        "funde": [{"art": art_name(e["art"]), "name": e["name"], "pfad": e.get("pfad") or e.get("detail") or "",
                   "ampel": e["ampel"], "grund": e.get("grund", "")} for e in funde[:MAX_FUNDE]],
    }


def bericht_schreiben(start: float, ende: float, e: dict) -> Path:
    """Bericht als Markdown in Berichte/ – dort liest ihn auch NemiCLI (Gedächtnis, Quelle „wache“)."""
    uhr = time.strftime("%d.%m.%Y %H:%M", time.localtime(start))
    z = [f"# Schnellscan vom {uhr}", "",
         f"- Dauer: {max(1, round(ende - start))} s",
         f"- Geprüft: {e['prozesse']} laufende Programme, {e['system']} Einträge (Autostart, Dienste, Aufgaben, "
         f"Treiber, Netz), {e['dateien']} startbare Dateien in Temp, Downloads und Autostart-Ordnern",
         f"- Ergebnis: {e['rot']} rot, {e['gelb']} gelb, {e['alarme']} neue Alarme", ""]
    if e["funde"]:
        z += ["## Funde", "", "| Ampel | Art | Name | Pfad | Grund |", "|---|---|---|---|---|"]
        z += [f"| {f['ampel']} | {f['art']} | {f['name']} | {f['pfad']} | {f['grund']} |".replace("\n", " ")
              for f in e["funde"]]
    else:
        z.append("Keine roten oder gelben Funde.")
    if e["fehler"]:
        z += ["", "## Nicht erfasst", ""] + [f"- {f}" for f in e["fehler"]]
    BERICHTE.mkdir(parents=True, exist_ok=True)
    pfad = BERICHTE / f"Schnellscan_{time.strftime('%Y-%m-%d_%H%M%S', time.localtime(start))}.md"
    pfad.write_text("\n".join(z) + "\n", encoding="utf-8", errors="backslashreplace")
    return pfad


def art_name(art: str) -> str:
    from .vollscan import _ART_NAME as VS
    return _ART_NAME.get(art) or VS.get(art, art)


# ---------------------------------------------------------------------------
# Starten und Anhalten
# ---------------------------------------------------------------------------

def befehl(install_ordner: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        from paths import exe_ohne_fenster
        return [str(exe_ohne_fenster()), "--schnellscan"]
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    return [str(pythonw if pythonw.exists() else python), str(install_ordner / "main.py"), "--schnellscan"]


def starten(install_ordner: Path) -> str:
    if laeuft():
        return "Der Schnellscan läuft schon."
    ordner_anlegen()
    STOPP.unlink(missing_ok=True)
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
             | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        subprocess.Popen(befehl(install_ordner), cwd=str(install_ordner), creationflags=flags, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return f"Start fehlgeschlagen: {exc}"
    return "Schnellscan gestartet."


def stoppen() -> str:
    if not laeuft():
        return "Es läuft kein Schnellscan."
    ordner_anlegen()
    STOPP.write_text(str(time.time()), encoding="utf-8")
    return "Schnellscan hält an."


def hauptprogramm() -> int:
    """Einstieg für `--schnellscan`."""
    ordner_anlegen()
    from . import scanlauf
    if laeuft() or not scanlauf.sperre_nehmen("schnell"):
        return 0
    try:
        STOPP.unlink(missing_ok=True)
        from .vollscan import Baseline, _hintergrundmodus
        _hintergrundmodus()
        baseline = Baseline()
        try:
            baseline.aktualisieren()
            return Lauf(baseline=baseline).starten()
        except Exception as exc:
            z = stand_lesen()
            z.update(phase="fehler", fehlertext=repr(exc)[:500], ende=time.time())
            _stand_schreiben(z)
            return 1
        finally:
            baseline.schliessen()
    finally:
        scanlauf.sperre_lassen("schnell")
