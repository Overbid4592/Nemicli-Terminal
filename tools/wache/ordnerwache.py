"""ordnerwache.py – ausgewählte Ordner bewachen: SHA-256 je Datei, verschlüsselte Kopien, Quarantäne.

Ablage: <Schlüsselordner>\\ordnerwache\\ – Datei-Werkzeuge und Befehle der KI erreichen den Schlüsselordner nicht.
  liste.json        bewachte Ordner; schreibt nur das Wache-Fenster
  stand.json        Zustand je Ordner; schreibt nur der Dienst
  quarantaene.json  Einträge der Quarantäne; schreibt nur der Dienst
  auftraege\\        Klicks aus dem Fenster (übernehmen, zurückholen, drin lassen); führt der Dienst aus
  schluessel.bin    AES-Schlüssel im Windows-Schloss (DPAPI)
  tresor\\<id>\\     Kopien, Verzeichnis (index.bin) und noch nicht Lesbares (rest.bin) je Ordner; rest.bin
                    entsteht nur nach vollständigem Einlesen
  quarantaene\\      isolierte Dateien
Kopien, Verzeichnisse und isolierte Dateien sind mit AES-256-GCM verschlüsselt (Stücke zu 4 MiB, Zähler und
Ende im Nonce: vertauschte oder abgeschnittene Stücke fallen auf).

Was der Dienst bei einer Veränderung tut:
  geändert  neue Fassung in die Quarantäne, Original aus dem Tresor zurück
  neu       in die Quarantäne, aus dem Ordner genommen
  gelöscht  Eintrag in der Quarantäne; das Original kommt nur auf Klick zurück
Gelöscht wird nichts, was der Nutzer nicht per Klick bestätigt hat.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import secrets
import struct
import threading
import time
import uuid
from fnmatch import fnmatch
from itertools import islice
from pathlib import Path

from .zeichen import beobachter_tot, watchdog_haerten

STUECK = 4 << 20
MAX_KOPIE = 512 << 20              # größere Dateien: nur SHA-256, keine Kopie
MIN_FREI = 5 << 30                 # so viel Platz bleibt auf dem Laufwerk des Tresors frei
MAX_DATEIEN = 100_000
MAX_ORDNER = 20
RUHE_S = 3.0                       # so lange nach dem letzten Ereignis warten (Datei wird noch geschrieben)
VERSUCHE = 20                      # gesperrte Datei: so oft erneut versuchen (alle RUHE_S Sekunden)
VOLLPRUEFUNG_S = 600
LEBENSZEICHEN_S = 30               # älterer Stand: Dienst läuft nicht
MAX_ERLEDIGT = 300
ALTBESTAND_MIN = 20                # ab so vielen unbekannten Dateien gilt ein altes Verzeichnis als unvollständig
WIEDER_MELDEN_S = 600              # dieselbe Veränderung höchstens so oft erneut melden
_KOPF = b"NWO1"
_EIGENE_ENDUNG = ".nemiow"
# Arbeitsdateien von Windows und Programmen: kommen und gehen ständig, sind keine Inhalte
AUSNAHMEN = ("desktop.ini", "thumbs.db", "~$*", ".~lock.*", "*.tmp", "*.crdownload", "*.part", "*.partial",
             "*" + _EIGENE_ENDUNG)

ART_TEXT = {"geaendert": "geändert", "neu": "neu", "geloescht": "gelöscht"}


# ---------------------------------------------------------------------------------------------- Ablage


def basis() -> Path:
    import eigenbereich
    return eigenbereich.schluessel_datei().parent / "ordnerwache"


def _json_lesen(name: str, leer):
    try:
        d = json.loads((basis() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return leer
    return d if isinstance(d, type(leer)) else leer


def _json_schreiben(name: str, daten) -> None:
    pfad = basis() / name
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f"{pfad.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(daten, indent=1), encoding="utf-8")
    for _ in range(20):                    # das Fenster liest gerade: kurz warten
        try:
            os.replace(tmp, pfad)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, pfad)


def _liste_lesen(name: str) -> list:
    """Liste aus der Datei, sonst aus ihrer Sicherung. Beide fehlen: leer. Sonst OSError (gerade gesperrt) oder
    ValueError (kaputt) – eine nicht lesbare Liste ist nicht leer."""
    fehler = None
    for n in (name, name + ".bak"):
        try:
            d = json.loads((basis() / n).read_text(encoding="utf-8"))
            if isinstance(d, list):
                return d
            fehler = fehler or ValueError(f"{n}: keine Liste")
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as exc:
            fehler = fehler or exc
    if fehler is not None:
        raise fehler
    return []


def _liste_schreiben(name: str, daten: list) -> None:
    _json_schreiben(name, daten)
    try:
        _json_schreiben(name + ".bak", daten)
    except OSError as exc:
        _vermerken(f"Ordnerwache: Sicherung von {name} nicht geschrieben ({exc})")


def _liste_zum_aendern(name: str) -> list:
    """Wie _liste_lesen. Ist sie samt Sicherung kaputt, bleibt sie als .kaputt liegen und eine neue beginnt."""
    try:
        return _liste_lesen(name)
    except ValueError as exc:
        try:
            os.replace(basis() / name, basis() / f"{name}.kaputt")
        except FileNotFoundError:
            pass
        _vermerken(f"Ordnerwache: {name} war nicht lesbar und liegt als .kaputt daneben ({exc})")
        return []


def _ordner_eintraege(roh: list) -> list[dict]:
    return [o for o in roh if isinstance(o, dict) and o.get("id") and o.get("pfad")]


def liste() -> list[dict]:
    try:
        return _ordner_eintraege(_liste_lesen("liste.json"))
    except (OSError, ValueError):
        return []


def stand() -> dict:
    return _json_lesen("stand.json", {})


def eintraege() -> list[dict]:
    try:
        return [e for e in _liste_lesen("quarantaene.json") if isinstance(e, dict) and e.get("id")]
    except (OSError, ValueError):
        return []


def dienst_laeuft(st: dict | None = None) -> bool:
    st = stand() if st is None else st
    return time.time() - float(st.get("laeuft") or 0) < LEBENSZEICHEN_S


# ---------------------------------------------------------------------------------------------- Fenster


def _geschuetzte_orte() -> list[Path]:
    orte = []
    for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "APPDATA",
              "LOCALAPPDATA"):
        if os.environ.get(v):
            orte.append(Path(os.environ[v]))
    try:
        import paths
        orte += [Path(paths.INSTALL), Path(paths.DATEN)]
    except Exception:
        pass
    try:
        import schutzsoftware
        orte += list(schutzsoftware.ordner())
    except Exception:
        pass
    orte.append(basis().parent)
    return orte


def _unter(kind: Path, eltern: Path) -> bool:
    k, e = str(kind).casefold().rstrip("\\/"), str(eltern).casefold().rstrip("\\/")
    return k == e or k.startswith(e + os.sep)


def ordner_pruefen(pfad: str, vorhandene: list[dict] | None = None) -> tuple[Path | None, str]:
    """(aufgelöster Ordner, "") oder (None, Grund)."""
    try:
        p = Path(pfad).expanduser().resolve()
    except (OSError, ValueError):
        return None, "Diesen Pfad kann die Wache nicht lesen."
    if not p.is_dir():
        return None, "Das ist kein Ordner, oder es gibt ihn nicht."
    if p == Path(p.anchor):
        return None, "Ein ganzes Laufwerk ist zu groß – bitte einen Ordner darin wählen."
    for ort in _geschuetzte_orte():
        try:
            ort = ort.resolve()
        except OSError:
            continue
        if _unter(p, ort) or _unter(ort, p):
            return None, ("Hier arbeiten Windows, Programme oder NemiCLI selbst ständig – diesen Ordner bewacht die "
                          "Wache nicht.")
    for o in vorhandene if vorhandene is not None else liste():
        if _unter(p, Path(o["pfad"])) or _unter(Path(o["pfad"]), p):
            return None, f"Liegt in oder über „{o.get('name') or o['pfad']}“, der schon bewacht wird."
    return p, ""


NICHT_LESBAR = "Die Liste der Ordner ist gerade nicht lesbar – bitte gleich noch einmal."
ENTFERNT = "entfernt"                       # Merkdatei im Tresor-Ordner: vom Nutzer aus der Liste genommen


def ordner_hinzufuegen(pfad: str) -> tuple[bool, str]:
    try:
        alle = _ordner_eintraege(_liste_zum_aendern("liste.json"))
    except OSError:
        return False, NICHT_LESBAR
    if len(alle) >= MAX_ORDNER:
        return False, f"Mehr als {MAX_ORDNER} Ordner bewacht die Wache nicht."
    p, grund = ordner_pruefen(pfad, alle)
    if p is None:
        return False, grund
    alle.append({"id": uuid.uuid4().hex[:12], "pfad": str(p), "name": p.name or str(p), "an": True,
                 "seit": time.time()})
    _liste_schreiben("liste.json", alle)
    return True, f"„{p.name}“ wird jetzt eingelesen und danach bewacht."


def _liste_aendern(oid: str, **werte) -> bool:
    try:
        alle = _ordner_eintraege(_liste_lesen("liste.json"))
    except (OSError, ValueError):
        return False
    for o in alle:
        if o["id"] == oid:
            o.update(werte)
            _liste_schreiben("liste.json", alle)
            return True
    return False


def ordner_schalten(oid: str, an: bool) -> bool:
    return _liste_aendern(oid, an=bool(an))


def ordner_umbenennen(oid: str, name: str) -> bool:
    name = " ".join(str(name or "").split())[:60]
    return bool(name) and _liste_aendern(oid, name=name)


def ordner_entfernen(oid: str) -> bool:
    """Aus der Liste nehmen; seine Kopien im Tresor räumt der Dienst weg. Die Dateien im Ordner bleiben."""
    try:
        alle = _ordner_eintraege(_liste_lesen("liste.json"))
    except (OSError, ValueError):
        return False
    rest = [o for o in alle if o["id"] != oid]
    if len(rest) == len(alle):
        return False
    ordner = basis() / "tresor" / oid
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / ENTFERNT).touch()                 # nur damit räumt der Dienst die Kopien weg
    _liste_schreiben("liste.json", rest)
    return True


AUFTRAEGE = ("uebernehmen", "zurueck", "bleibt")
WARTET = "Wartet, bis der Ordner eingelesen ist."


def auftrag(eintrag: str, art: str) -> bool:
    """Klick in der Quarantäne – ausgeführt vom Dienst."""
    if art not in AUFTRAEGE or not eintrag:
        return False
    ordner = basis() / "auftraege"
    ordner.mkdir(parents=True, exist_ok=True)
    name = f"{time.time_ns()}_{secrets.token_hex(3)}"
    (ordner / f"{name}.tmp").write_text(json.dumps({"eintrag": eintrag, "art": art}), encoding="utf-8")
    os.replace(ordner / f"{name}.tmp", ordner / f"{name}.json")
    return True


# ---------------------------------------------------------------------------------------------- Verschlüsselung


_SCHLUESSEL: dict[str, bytes] = {}


def verfuegbar() -> bool:
    try:
        import tresor
        return tresor.verfuegbar()
    except Exception:
        return False


def _schluessel() -> bytes:
    import tresor
    pfad = basis() / "schluessel.bin"
    if (k := _SCHLUESSEL.get(str(pfad))) is not None:
        return k
    if pfad.exists():
        k = tresor._dpapi(pfad.read_bytes(), False)
    else:
        k = secrets.token_bytes(32)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = pfad.with_suffix(".tmp")
        tmp.write_bytes(tresor._dpapi(k, True))
        os.replace(tmp, pfad)
    _SCHLUESSEL[str(pfad)] = k
    return k


def _nonce(praefix: bytes, nr: int, letzt: bool) -> bytes:
    return praefix + struct.pack(">I", nr | (0x80000000 if letzt else 0))


def _verschluesseln_strom(ein, aus) -> tuple[str, int]:
    import tresor
    k, praefix, h, groesse, nr = _schluessel(), secrets.token_bytes(8), hashlib.sha256(), 0, 0
    aus.write(_KOPF + praefix)
    stueck = ein.read(STUECK)
    while True:
        naechstes = ein.read(STUECK) if stueck else b""
        h.update(stueck)
        groesse += len(stueck)
        chiffre, tag = tresor._aes_gcm(k, _nonce(praefix, nr, not naechstes), stueck)
        aus.write(struct.pack(">I", len(chiffre)) + chiffre + tag)
        if not naechstes:
            return h.hexdigest(), groesse
        stueck, nr = naechstes, nr + 1


def _entschluesseln_strom(ein, aus, gesamt: int) -> str:
    import tresor
    if ein.read(4) != _KOPF:
        raise ValueError("keine Ablage der Ordnerwache")
    k, praefix, h, nr = _schluessel(), ein.read(8), hashlib.sha256(), 0
    while True:
        kopf = ein.read(4)
        if len(kopf) < 4:
            raise ValueError("Ablage unvollständig")
        chiffre = ein.read(struct.unpack(">I", kopf)[0])
        tag = ein.read(16)
        letzt = ein.tell() >= gesamt
        klar, _ = tresor._aes_gcm(k, _nonce(praefix, nr, letzt), chiffre, tag)
        h.update(klar)
        aus.write(klar)
        if letzt:
            return h.hexdigest()
        nr += 1


def ablegen(quelle: Path, ziel: Path) -> tuple[str, int]:
    """Datei verschlüsselt nach `ziel`; gibt (SHA-256 des Inhalts, Größe)."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(ziel.name + ".tmp")
    try:
        with open(quelle, "rb") as ein, open(tmp, "wb") as aus:
            ergebnis = _verschluesseln_strom(ein, aus)
        os.replace(tmp, ziel)
    finally:
        tmp.unlink(missing_ok=True)
    return ergebnis


def herausholen(quelle: Path, ziel: Path, sha: str = "") -> str:
    """Ablage entschlüsselt nach `ziel` – erst daneben, geprüft, dann ersetzt. Gibt den SHA-256."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(f".{ziel.name}.{secrets.token_hex(3)}{_EIGENE_ENDUNG}")
    try:
        with open(quelle, "rb") as ein, open(tmp, "wb") as aus:
            h = _entschluesseln_strom(ein, aus, quelle.stat().st_size)
        if sha and h != sha:
            raise ValueError("Inhalt passt nicht zum SHA-256")
        os.replace(tmp, ziel)
    finally:
        tmp.unlink(missing_ok=True)
    return h


def _daten_verschluesseln(daten: bytes, ziel: Path) -> None:
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(ziel.name + ".tmp")
    with open(tmp, "wb") as aus:
        _verschluesseln_strom(io.BytesIO(daten), aus)
    os.replace(tmp, ziel)


def _daten_entschluesseln(quelle: Path) -> bytes:
    aus = io.BytesIO()
    with open(quelle, "rb") as ein:
        _entschluesseln_strom(ein, aus, quelle.stat().st_size)
    return aus.getvalue()


def sha256(pfad: Path) -> str:
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        while (stueck := f.read(STUECK)):
            h.update(stueck)
    return h.hexdigest()


# ---------------------------------------------------------------------------------------------- Dienst


def _ausnahme(name: str) -> bool:
    n = name.casefold()
    return any(fnmatch(n, m) for m in AUSNAHMEN)


class _Ordner:
    def __init__(self, eintrag: dict):
        self.id = eintrag["id"]
        self.pfad = Path(eintrag["pfad"])
        self.name = str(eintrag.get("name") or self.pfad.name)
        self.an = bool(eintrag.get("an", True))
        self.tresor = basis() / "tresor" / self.id
        self.index: dict[str, dict] = {}
        self.geladen = False
        self.schmutzig = False
        self.status, self.text, self.fortschritt = "liest_ein", "", -1
        self.geprueft = 0.0
        self.warten_bis = 0.0                      # Einlesen frühestens dann wieder versuchen
        self.offen: dict[str, list] = {}           # rel -> [letztes Ereignis, Versuche]
        self.unklar: set[str] = set()              # beim Einlesen nicht lesbar (Datei oder Ordner): nicht „neu“
        self.altbestand = False                    # Verzeichnis ohne rest.bin: Vollständigkeit unbekannt
        self._rest_abgelegt: set[str] | None = None

    def ist_unklar(self, rel: str) -> bool:
        while rel:
            if rel in self.unklar:
                return True
            rel = os.path.dirname(rel)
        return False

    def rel(self, pfad: str) -> str | None:
        """Pfad relativ zum Ordner; Kurzschreibweisen (C:\\PROGRA~1) werden erst aufgelöst."""
        for kandidat in (pfad, os.path.realpath(pfad)):
            try:
                r = os.path.relpath(kandidat, self.pfad)
            except ValueError:
                continue
            if r != "." and not r.startswith(".."):
                return r
        return None

    def index_laden(self) -> bool:
        datei = self.tresor / "index.bin"
        if not datei.exists():
            return False
        d = json.loads(_daten_entschluesseln(datei).decode("utf-8"))
        if not isinstance(d, dict):
            raise ValueError("Verzeichnis hat ein fremdes Format")
        self.index = d
        try:
            rest = json.loads(_daten_entschluesseln(self.tresor / "rest.bin").decode("utf-8"))
            self.unklar = {str(r) for r in rest}
            self._rest_abgelegt, self.altbestand = set(self.unklar), False
        except Exception:                          # fehlt bei älteren Ständen
            self.unklar, self._rest_abgelegt, self.altbestand = set(), None, True
        return True

    def index_speichern(self, vollstaendig: bool = False) -> None:
        """Schreibt nur ein vollständiges Verzeichnis (geladen oder gerade fertig eingelesen): Was darin fehlt, gilt
        beim nächsten Start als neu und käme in die Quarantäne."""
        if not self.schmutzig or not (self.geladen or vollstaendig):
            return
        # Offenes vor dem Verzeichnis vermerken und erst danach streichen: Ein Abbruch dazwischen macht nichts „neu“.
        if not self.altbestand:
            alt = self._rest_abgelegt
            if alt is None or self.unklar - alt:
                self._rest_schreiben(self.unklar | (alt or set()))
        _daten_verschluesseln(json.dumps(self.index).encode("utf-8"), self.tresor / "index.bin")
        if not self.altbestand and self._rest_abgelegt != self.unklar:
            self._rest_schreiben(self.unklar)
        self.schmutzig = False

    def _rest_schreiben(self, rest: set[str]) -> None:
        _daten_verschluesseln(json.dumps(sorted(rest)).encode("utf-8"), self.tresor / "rest.bin")
        self._rest_abgelegt = set(rest)


class Ordnerwache:
    """Läuft im Wache-Dienst: ein Faden, ein watchdog-Beobachter für alle Ordner."""

    def __init__(self, melden=None, aktiv=None):
        self._melden = melden or (lambda titel, text: None)
        self._aktiv = aktiv or (lambda: True)          # Schalter und Pause der Wache
        self.ordner: dict[str, _Ordner] = {}
        self._lock = threading.Lock()
        self._ende = threading.Event()
        self._observer = None
        self._beobachtet: tuple = ()
        self._beobachter_wieder = 0.0                  # nach einem gescheiterten Start frühestens dann erneut
        self._liste_stand: tuple | None = ()           # () = noch nie gelesen, None = Datei fehlt
        self._liste_fehler = False
        self._eintraege: list[dict] | None = None
        self._meldungen: list[str] = []
        self._faden: threading.Thread | None = None
        self._stand_alt: dict | None = None
        self._stand_zeit = 0.0

    # -- Laufen
    def starten(self) -> None:
        if not verfuegbar() or self._faden is not None:
            return
        self._faden = threading.Thread(target=self._laufen, daemon=True, name="wache-ordnerwache")
        self._faden.start()

    def beenden(self) -> None:
        self._ende.set()
        self._beobachter_stopp()
        if self._faden is not None:
            self._faden.join(timeout=10)
        for o in self.ordner.values():
            try:
                o.index_speichern()
            except Exception:
                pass

    def _laufen(self) -> None:
        while not self._ende.wait(1):
            try:
                self.takt()
            except Exception as exc:
                _vermerken(f"Ordnerwache: {type(exc).__name__}: {exc}")

    def takt(self) -> None:
        """Ein Schritt: Liste abgleichen, Aufträge, Ereignisse, Vollprüfung, Stand schreiben."""
        aktiv = bool(self._aktiv())
        self._liste_abgleichen()
        try:
            self._liste_q()
        except OSError:                             # gerade gesperrt: ohne sie nichts isolieren, gleich noch einmal
            return
        self._auftraege()
        if not aktiv:
            self._beobachter_stopp()
        for o in list(self.ordner.values()):
            if self._ende.is_set():
                return
            if not aktiv or not o.an:
                o.status = "aus" if not o.an else "pause"
                continue
            try:                                    # ein Fehler in einem Ordner hält die übrigen nicht auf
                if not o.geladen:
                    if time.time() >= o.warten_bis:
                        self._einlesen(o)
                    continue
                self._offene(o)
                if time.time() - o.geprueft > VOLLPRUEFUNG_S:
                    self._vollpruefung(o)
                o.index_speichern()
            except Exception as exc:
                _vermerken(f"Ordnerwache: {o.id}: {type(exc).__name__}: {exc}")
        if aktiv:
            self._beobachter_abgleichen()
        self._stand_schreiben(aktiv)
        if self._meldungen:
            text, self._meldungen = " · ".join(self._meldungen[:3]), []
            self._melden("📁 Ordnerwache", text)

    # -- Liste
    def _liste_abgleichen(self) -> None:
        try:
            st = (basis() / "liste.json").stat()
            kennung = (st.st_mtime_ns, st.st_size)
        except OSError:
            kennung = None
        if kennung == self._liste_stand:
            return
        try:
            neu = {e["id"]: e for e in _ordner_eintraege(_liste_lesen("liste.json"))}
        except (OSError, ValueError) as exc:         # nicht lesbar heißt nicht leer: alles bleibt, wie es ist
            if not self._liste_fehler:
                self._liste_fehler = True
                _vermerken(f"Ordnerwache: Liste nicht lesbar, bewacht wird weiter wie bisher ({exc})")
            return
        self._liste_stand, self._liste_fehler = kennung, False
        try:                                         # auch entfernt, während der Dienst nicht lief
            for d in (basis() / "tresor").iterdir():
                if d.is_dir() and d.name not in neu and (d / ENTFERNT).exists():
                    _ordner_leeren(d)
        except OSError:
            pass
        for oid in list(self.ordner):
            if oid not in neu:                       # entfernt: Kopien weg, die Dateien im Ordner bleiben
                o = self.ordner.pop(oid)
                if (o.tresor / ENTFERNT).exists():
                    _ordner_leeren(o.tresor)
        for oid, e in neu.items():
            if oid in self.ordner:
                o = self.ordner[oid]
                o.name, o.an = str(e.get("name") or o.name), bool(e.get("an", True))
            else:
                self.ordner[oid] = _Ordner(e)

    # -- Beobachter
    def _beobachter_abgleichen(self) -> None:
        soll = tuple(sorted(str(o.pfad) for o in self.ordner.values() if o.an and o.geladen
                            and o.pfad.is_dir()))         # ein fehlender Ordner nähme sonst allen die Echtzeit
        if soll == self._beobachtet and (not soll or (self._observer is not None and not beobachter_tot(self._observer))):
            return
        if time.monotonic() < self._beobachter_wieder:
            return
        self._beobachter_stopp()
        if not soll:
            return
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
        wache = self
        watchdog_haerten()

        class _H(FileSystemEventHandler):
            def on_any_event(self, e):
                for p in (getattr(e, "src_path", ""), getattr(e, "dest_path", "")):
                    if p:
                        wache._ereignis(os.fsdecode(p))

        self._observer = Observer()
        for p in soll:
            try:
                self._observer.schedule(_H(), p, recursive=True)
            except (OSError, PermissionError) as exc:
                _vermerken(f"Ordnerwache: {p} nicht beobachtbar ({exc})")
        try:
            self._observer.start()
        except Exception as exc:                     # ohne Echtzeit bleibt die Vollprüfung
            _vermerken(f"Ordnerwache: Beobachter nicht gestartet ({type(exc).__name__}: {exc})")
            self._beobachter_stopp()
            self._beobachter_wieder = time.monotonic() + 30
            return
        self._beobachtet = soll
        for o in self.ordner.values():              # was zwischen Einlesen und Beobachten geschah
            o.geprueft = 0.0

    def _beobachter_stopp(self) -> None:
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=3)
            except Exception:
                pass
            self._observer = None
        self._beobachtet = ()

    def _ereignis(self, pfad: str) -> None:
        for o in list(self.ordner.values()):
            if (rel := o.rel(pfad)) is not None:
                with self._lock:
                    o.offen.setdefault(rel, [0.0, 0])[0] = time.monotonic()
                return

    # -- Einlesen
    def _einlesen(self, o: _Ordner) -> None:
        try:
            if o.index_laden():
                o.geladen, o.status, o.geprueft = True, "bewacht", 0.0
                return
        except Exception as exc:
            o.status, o.text = "fehler", f"Verzeichnis im Tresor nicht lesbar ({type(exc).__name__}) – neu einlesen."
            _vermerken(f"Ordnerwache: Index {o.id} nicht lesbar: {exc}")
        if not o.pfad.is_dir():
            o.status, o.text = "fehler", "Den Ordner gibt es nicht mehr."
            return
        nicht_lesbar: list[str] = []
        dateien = list(islice(self._dateien(o, nicht_lesbar), MAX_DATEIEN + 1))
        if "." in nicht_lesbar:                      # ein leeres Verzeichnis machte später alles „neu“
            o.status, o.text = "fehler", "Der Ordner ist gerade nicht lesbar."
            return
        if len(dateien) > MAX_DATEIEN:
            o.status, o.text = "fehler", f"Mehr als {MAX_DATEIEN:,} Dateien – zu groß zum Bewachen.".replace(",", ".")
            o.warten_bis = time.time() + VOLLPRUEFUNG_S
            return
        o.status, o.index, o.unklar, o.altbestand = "liest_ein", {}, set(nicht_lesbar), False
        for i, rel in enumerate(dateien):
            if self._ende.is_set():
                return
            o.fortschritt = int(i * 100 / max(1, len(dateien)))
            if i % 50 == 0:
                self._stand_schreiben(True)
            try:
                self._aufnehmen(o, rel)
            except FileNotFoundError:
                continue
            except OSError as exc:
                o.unklar.add(rel)                    # gesperrt: wird aufgenommen, sobald sie lesbar ist
                _vermerken(f"Ordnerwache: {rel} nicht eingelesen ({exc})")
        o.schmutzig = True
        o.index_speichern(vollstaendig=True)
        o.geladen, o.status, o.fortschritt, o.geprueft = True, "bewacht", -1, time.time()
        o.text = ""
        n = len(o.index)
        self._meldungen.append(f"„{o.name}“ eingelesen ({n} Datei{'' if n == 1 else 'en'}) – wird jetzt bewacht")

    def _dateien(self, o: _Ordner, nicht_lesbar: list[str] | None = None):
        """Dateien relativ zum Ordner; nicht lesbare Unterordner landen in `nicht_lesbar`."""
        def fehler(exc: OSError) -> None:
            if nicht_lesbar is not None and exc.filename and not isinstance(exc, FileNotFoundError):
                nicht_lesbar.append(os.path.relpath(exc.filename, o.pfad))

        for wurzel, ordner, namen in os.walk(o.pfad, onerror=fehler, followlinks=False):
            ordner[:] = [n for n in ordner if not os.path.islink(os.path.join(wurzel, n))]
            for n in namen:
                if not _ausnahme(n):
                    p = os.path.join(wurzel, n)
                    if os.path.isfile(p) and not os.path.islink(p):
                        yield os.path.relpath(p, o.pfad)

    def _platz(self, groesse: int) -> bool:
        try:
            import shutil
            return shutil.disk_usage(basis()).free - groesse > MIN_FREI
        except OSError:
            return False

    def _aufnehmen(self, o: _Ordner, rel: str) -> dict:
        """Datei ins Verzeichnis, mit Kopie, wenn sie nicht zu groß ist."""
        p = o.pfad / rel
        st = p.stat()
        if st.st_size <= MAX_KOPIE and self._platz(st.st_size):
            tmp = o.tresor / f"neu_{secrets.token_hex(4)}"
            sha, _ = ablegen(p, tmp)
            ziel = o.tresor / sha
            if ziel.exists():
                tmp.unlink(missing_ok=True)
            else:
                os.replace(tmp, ziel)
            kopie = True
        else:
            sha, kopie = sha256(p), False
        o.index[rel] = {"s": sha, "g": st.st_size, "m": st.st_mtime_ns, "k": kopie}
        o.schmutzig = True
        return o.index[rel]

    # -- Prüfen
    def _offene(self, o: _Ordner) -> None:
        jetzt = time.monotonic()
        with self._lock:
            reif = [r for r, (t, _v) in o.offen.items() if jetzt - t >= RUHE_S]
        for rel in reif:
            with self._lock:
                versuche = o.offen.pop(rel, [0, 0])[1]
            try:
                self._abgleichen(o, rel)
            except PermissionError:
                if versuche + 1 < VERSUCHE:
                    with self._lock:
                        o.offen.setdefault(rel, [jetzt, versuche + 1])
                else:
                    self._melden_gesperrt(o, rel)
            except Exception as exc:
                _vermerken(f"Ordnerwache: {rel}: {type(exc).__name__}: {exc}")

    def _vollpruefung(self, o: _Ordner) -> None:
        if not o.pfad.is_dir():
            o.status, o.text = "fehler", "Den Ordner gibt es nicht mehr."
            o.geprueft = time.time()
            return
        nicht_lesbar: list[str] = []
        gesehen = set()
        if o.altbestand:
            self._altbestand_ergaenzen(o)
        for rel in self._dateien(o, nicht_lesbar):
            gesehen.add(rel)
            try:
                self._abgleichen(o, rel)
            except PermissionError:
                if rel not in o.index and o.ist_unklar(rel) and rel not in o.unklar:
                    o.unklar.add(rel)                # ihr Ordner wird gleich gestrichen, sie bleibt vermerkt
                    o.schmutzig = True
                with self._lock:
                    o.offen.setdefault(rel, [time.monotonic(), 0])
            except Exception as exc:
                _vermerken(f"Ordnerwache: {rel}: {type(exc).__name__}: {exc}")
        for rel in [r for r in o.index if r not in gesehen]:
            try:
                self._abgleichen(o, rel)
            except Exception as exc:
                _vermerken(f"Ordnerwache: {rel}: {type(exc).__name__}: {exc}")
        erledigt = {r for r in o.unklar if r not in nicht_lesbar
                    and ((o.pfad / r).is_dir() or not os.path.lexists(o.pfad / r))}
        if erledigt:
            o.unklar -= erledigt
            o.schmutzig = True
        o.geprueft = time.time()
        o.status, o.text = "bewacht", ""

    def _altbestand_ergaenzen(self, o: _Ordner) -> None:
        """Ältere Verzeichnisse sagen nicht, ob das Einlesen fertig wurde. Fehlen darin viele Dateien, wurde es
        vermutlich abgebrochen: Sie werden nachgetragen statt in die Quarantäne verschoben. Gilt nur einmal."""
        fehlt = {r for r in self._dateien(o) if r not in o.index}
        if len(fehlt) > max(ALTBESTAND_MIN, len(o.index) // 10):
            o.unklar |= fehlt
            self._meldungen.append(f"„{o.name}“: {len(fehlt)} Dateien nachträglich eingelesen – das erste Einlesen war "
                                   "nicht fertig geworden")
        o.altbestand, o.schmutzig = False, True

    def _abgleichen(self, o: _Ordner, rel: str) -> None:
        p = o.pfad / rel
        alt = o.index.get(rel)
        if p.is_dir() and not p.is_symlink():              # neuer oder verschobener Ordner: seine Dateien
            for wurzel, _o, namen in os.walk(p):
                for n in namen:
                    if not _ausnahme(n):
                        self._abgleichen(o, os.path.relpath(os.path.join(wurzel, n), o.pfad))
            return
        if _ausnahme(p.name):
            return
        if not p.exists():
            if alt is not None:
                self._geloescht(o, rel, alt)
            else:                                           # ganzer Ordner weg: alles darunter
                vorne = rel.rstrip("\\/") + os.sep
                for r in [r for r in o.index if r.startswith(vorne)]:
                    self._abgleichen(o, r)
            return
        if not p.is_file() or p.is_symlink():
            return
        st = p.stat()
        if alt is not None and alt["g"] == st.st_size and alt["m"] == st.st_mtime_ns and not alt.get("f"):
            return
        if alt is None and o.ist_unklar(rel):               # lag schon beim Einlesen da, war nur nicht lesbar
            self._aufnehmen(o, rel)
            o.unklar.discard(rel)
            return
        sha = sha256(p)
        if alt is not None and alt["s"] == sha:
            alt.update(g=st.st_size, m=st.st_mtime_ns)
            alt.pop("f", None)
            o.schmutzig = True
            return
        if self._schon_gemeldet(o.id, rel, sha):
            return
        if alt is None:
            self._neu(o, rel, p, sha)
        else:
            self._geaendert(o, rel, p, sha, alt)

    # -- Quarantäne
    def _liste_q(self) -> list[dict]:
        if self._eintraege is None:
            self._eintraege = [e for e in _liste_zum_aendern("quarantaene.json") if isinstance(e, dict) and e.get("id")]
        return self._eintraege

    def _q_speichern(self) -> None:
        q = self._liste_q()
        erledigt = [e for e in q if e.get("zustand") in ("uebernommen", "zurueck")]
        if len(erledigt) > MAX_ERLEDIGT:
            weg = {e["id"] for e in erledigt[MAX_ERLEDIGT:]}
            q[:] = [e for e in q if e["id"] not in weg]
        _liste_schreiben("quarantaene.json", q)

    def _bekannt(self, oid: str, rel: str, sha: str) -> list[dict]:
        return [e for e in self._liste_q() if e.get("ordner") == oid and e.get("rel") == rel
                and e.get("sha_neu") == sha and e.get("zustand") in ("offen", "bleibt")]

    def _schon_gemeldet(self, oid: str, rel: str, sha: str) -> bool:
        """Gemeldet und bewusst im Ordner gelassen (keine Ablage). Isoliertes, das wiederkommt, wird neu behandelt."""
        return any(not e.get("datei") for e in self._bekannt(oid, rel, sha))

    def _isoliert(self, o: _Ordner, rel: str, art: str, sha: str, groesse: int, name: str, **felder) -> None:
        """Eintrag zu einer frischen Ablage. Gibt es dieselbe Veränderung schon, übernimmt ihr Eintrag die neue Ablage –
        sonst füllte ein Programm, das die Datei immer wieder schreibt, die Quarantäne."""
        e = next((x for x in self._bekannt(o.id, rel, sha) if x.get("datei") and x.get("art") == art), None)
        if e is None:
            self._eintrag(o, rel, art, sha_neu=sha, groesse=groesse, datei=name, **felder)
            return
        alt, zuletzt = e["datei"], float(e.get("zeit") or 0)
        e.update(datei=name, zeit=time.time(), groesse=groesse)
        self._q_speichern()
        (basis() / "quarantaene" / alt).unlink(missing_ok=True)
        if e["zustand"] == "offen" and time.time() - zuletzt >= WIEDER_MELDEN_S:
            self._meldungen.append(f"{Path(rel).name} wieder {ART_TEXT[art]} in „{o.name}“")

    def _eintrag(self, o: _Ordner, rel: str, art: str, **felder) -> dict:
        e = {"id": uuid.uuid4().hex[:12], "ordner": o.id, "ordner_name": o.name, "pfad": str(o.pfad / rel),
             "rel": rel, "art": art, "zeit": time.time(), "zustand": "offen", "datei": "", "hinweis": "", **felder}
        self._liste_q().insert(0, e)
        self._q_speichern()
        self._meldungen.append(f"{Path(rel).name} {ART_TEXT[art]} in „{o.name}“")
        return e

    def _isolieren(self, p: Path) -> tuple[str, str, int]:
        """Datei verschlüsselt in die Quarantäne; gibt (Name der Ablage, SHA-256, Größe). Der SHA-256 ist der des
        abgelegten Inhalts – änderte sich die Datei seit dem Erkennen, passt er trotzdem zur Ablage."""
        name = uuid.uuid4().hex
        ziel = basis() / "quarantaene" / name
        sha, groesse = ablegen(p, ziel)
        return name, sha, groesse

    def _neu(self, o: _Ordner, rel: str, p: Path, sha: str) -> None:
        groesse = p.stat().st_size
        if groesse > MAX_KOPIE or not self._platz(groesse):
            self._eintrag(o, rel, "neu", sha_neu=sha, groesse=groesse,
                          hinweis="Zu groß für die Quarantäne – die Datei liegt noch im Ordner.")
            return
        name, sha, groesse = self._isolieren(p)
        try:
            p.unlink()                                  # liegt verschlüsselt in der Quarantäne
        except OSError:
            (basis() / "quarantaene" / name).unlink(missing_ok=True)
            raise
        self._isoliert(o, rel, "neu", sha, groesse, name)

    def _geaendert(self, o: _Ordner, rel: str, p: Path, sha: str, alt: dict) -> None:
        groesse = p.stat().st_size
        original = o.tresor / alt["s"]
        if not alt.get("k") or not original.exists() or groesse > MAX_KOPIE or not self._platz(groesse):
            self._eintrag(o, rel, "geaendert", sha_alt=alt["s"], sha_neu=sha, groesse=groesse,
                          hinweis="Keine Kopie des Originals – die geänderte Datei liegt noch im Ordner.")
            return
        name, sha, groesse = self._isolieren(p)
        try:
            herausholen(original, p, alt["s"])
        except OSError:
            (basis() / "quarantaene" / name).unlink(missing_ok=True)
            raise
        except Exception as exc:                       # Kopie beschädigt: die Datei im Ordner ist unberührt
            (basis() / "quarantaene" / name).unlink(missing_ok=True)
            _vermerken(f"Ordnerwache: Kopie von {rel} nicht nutzbar: {type(exc).__name__}: {exc}")
            if not self._schon_gemeldet(o.id, rel, sha):
                self._eintrag(o, rel, "geaendert", sha_alt=alt["s"], sha_neu=sha, groesse=groesse,
                              hinweis="Die Kopie des Originals ist beschädigt – die geänderte Datei liegt noch im Ordner.")
            return
        st = p.stat()
        alt.update(g=st.st_size, m=st.st_mtime_ns)
        o.schmutzig = True
        self._isoliert(o, rel, "geaendert", sha, groesse, name, sha_alt=alt["s"],
                       hinweis="Das Original liegt wieder im Ordner.")

    def _geloescht(self, o: _Ordner, rel: str, alt: dict) -> None:
        if alt.get("f"):
            return
        alt["f"] = True
        o.schmutzig = True
        self._eintrag(o, rel, "geloescht", sha_alt=alt["s"], groesse=alt["g"],
                      hinweis="" if alt.get("k") else "Keine Kopie im Tresor – zurückholen geht nicht.")

    def _melden_gesperrt(self, o: _Ordner, rel: str) -> None:
        if any(e.get("ordner") == o.id and e.get("rel") == rel and e.get("zustand") == "offen"
               and e.get("sha_neu") == "" for e in self._liste_q()):
            return
        self._eintrag(o, rel, "neu" if rel not in o.index else "geaendert", sha_neu="",
                      hinweis="Ein Programm hält die Datei offen – sie liegt noch im Ordner.")

    # -- Aufträge aus dem Fenster
    def _auftraege(self) -> None:
        ordner = basis() / "auftraege"
        try:
            dateien = sorted(ordner.glob("*.json"))
        except OSError:
            return
        for d in dateien:
            try:
                a = json.loads(d.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                a = {}
            e = next((x for x in self._liste_q() if x["id"] == a.get("eintrag")), None)
            if e is not None and a.get("art") in ("uebernehmen", "zurueck") and \
                    (o := self.ordner.get(e.get("ordner", ""))) is not None and not self._verzeichnis_da(o):
                if e.get("hinweis") != WARTET:             # Auftrag bleibt liegen, bis das Verzeichnis da ist
                    e["hinweis"] = WARTET
                    self._q_speichern()
                continue
            d.unlink(missing_ok=True)
            if e is None or a.get("art") not in AUFTRAEGE:
                continue
            try:
                e["hinweis"] = self._ausfuehren(e, a["art"])
            except Exception as exc:
                e["hinweis"] = f"Hat nicht geklappt: {type(exc).__name__}: {exc}"
            self._q_speichern()

    @staticmethod
    def _verzeichnis_da(o: _Ordner) -> bool:
        """Aufträge ändern das Verzeichnis und kommen auch bei Pause oder gleich nach dem Start: vorher laden."""
        if not o.geladen:
            try:
                o.geladen = o.index_laden()
            except Exception:
                return False
        return o.geladen

    def _ausfuehren(self, e: dict, art: str) -> str:
        if art == "bleibt":
            e["zustand"] = "bleibt"
            return "Bleibt in der Quarantäne."
        o = self.ordner.get(e.get("ordner", ""))
        p = Path(e["pfad"])
        blob = basis() / "quarantaene" / e["datei"] if e.get("datei") else None
        if art == "zurueck":
            if e["art"] != "geloescht":
                return "Zurückholen gibt es nur für gelöschte Dateien."
            if o is None or not (o.tresor / e["sha_alt"]).exists():
                return "Keine Kopie im Tresor."
            if p.exists():
                p = _freier_name(p)
            herausholen(o.tresor / e["sha_alt"], p, e["sha_alt"])
            rel = o.rel(str(p))
            o.index[rel] = {"s": e["sha_alt"], "g": p.stat().st_size, "m": p.stat().st_mtime_ns, "k": True}
            o.schmutzig = True
            o.index_speichern()
            e["zustand"] = "zurueck"
            return f"Zurückgeholt: {p.name}"
        # übernehmen
        if e["art"] == "geloescht":
            if o is not None and p.exists():                # inzwischen wieder da: weiter bewachen, nicht „neu“
                o.geprueft = 0.0
                e["zustand"] = "uebernommen"
                return "Die Datei ist wieder da und bleibt bewacht."
            if o is not None:
                alt = o.index.pop(e["rel"], None)
                o.schmutzig = True
                o.index_speichern()
                if alt and alt.get("k") and not any(v["s"] == alt["s"] for v in o.index.values()):
                    (o.tresor / alt["s"]).unlink(missing_ok=True)
            e["zustand"] = "uebernommen"
            return "Bleibt gelöscht."
        if blob is None:                                    # nicht isoliert: liegt noch im Ordner
            if o is not None and p.exists():
                self._aufnehmen(o, e["rel"])
                o.index_speichern()
            e["zustand"] = "uebernommen"
            return "Übernommen."
        if e["art"] == "neu" and p.exists():
            p = _freier_name(p)
        if o is not None:                                   # erst das Verzeichnis, dann die Datei: kein neuer Alarm
            rel = o.rel(str(p))
            alt = o.index.get(rel)
            o.index[rel] = {"s": e["sha_neu"], "g": 0, "m": 0, "k": False}
        try:
            herausholen(blob, p, e["sha_neu"])
        except Exception:
            if o is not None:                               # sonst ginge die Zuordnung zum Original verloren
                if alt is None:
                    o.index.pop(rel, None)
                else:
                    o.index[rel] = alt
            raise
        if o is not None:
            self._aufnehmen(o, rel)
            if alt and alt.get("k") and alt["s"] != e["sha_neu"] and \
                    not any(v["s"] == alt["s"] for v in o.index.values()):
                (o.tresor / alt["s"]).unlink(missing_ok=True)
            o.index_speichern()
        blob.unlink(missing_ok=True)                         # der Inhalt liegt jetzt im Ordner und im Tresor
        e["zustand"], e["datei"] = "uebernommen", ""
        return f"Übernommen: {p.name}"

    # -- Stand
    def _stand_schreiben(self, aktiv: bool) -> None:
        """Bei jeder Änderung, sonst alle 10 s als Lebenszeichen."""
        inhalt = {"aktiv": aktiv,
                  "ordner": {o.id: {"status": o.status, "text": o.text, "dateien": len(o.index),
                                    "fortschritt": o.fortschritt, "geprueft": o.geprueft}
                             for o in self.ordner.values()}}
        if inhalt == self._stand_alt and time.monotonic() - self._stand_zeit < 10:
            return
        self._stand_alt, self._stand_zeit = inhalt, time.monotonic()
        _json_schreiben("stand.json", {"laeuft": time.time(), **inhalt})


def _freier_name(p: Path) -> Path:
    for i in range(1, 1000):
        k = p.with_name(f"{p.stem} (aus Quarantäne{'' if i == 1 else f' {i}'}){p.suffix}")
        if not k.exists():
            return k
    raise OSError("kein freier Name")


def _ordner_leeren(ordner: Path) -> None:
    """Kopien eines nicht mehr bewachten Ordners aus dem Tresor nehmen (nur innerhalb des Tresors)."""
    try:
        tresor = (basis() / "tresor").resolve()
        ordner = ordner.resolve()
    except OSError:
        return
    if ordner.parent != tresor or not ordner.is_dir():
        return
    for d in ordner.iterdir():
        if d.is_file():
            d.unlink(missing_ok=True)
    try:
        ordner.rmdir()
    except OSError:
        pass


def _vermerken(text: str) -> None:
    try:
        import debugbericht
        debugbericht.ereignis(text)
    except Exception:
        pass
