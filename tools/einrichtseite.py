"""einrichtseite.py – Daten und Ablauf der Seite 🧭 Einrichten im Controllcenter. Läuft ohne KI.

stand() prüft den PC und liefert die Schritte und die Modelle als fertige Texte. Lauf arbeitet eine Liste von Aufgaben
nacheinander ab (Installation ins venv, Modelle laden) und meldet den Fortschritt; anhalten lässt sich jeder Teil,
angefangene Downloads setzen beim nächsten Mal fort. Gestartet wird nur auf einen Klick des Nutzers.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Callable

BASIS = ("venv", "torch", "pakete")        # Reihenfolge der Installation: torch vor den Paketen, die darauf aufbauen
BASIS_TITEL = {"venv": "🐍 Python und venv", "torch": "🔥 PyTorch", "pakete": "📦 Pakete"}
TORCH_GROESSE = {"cuda": "rund 3 GB", "cpu": "rund 200 MB"}
PLATZ_RESERVE = 2**30
TAKT_S = 0.25
_ANTEIL = re.compile(r"([\d.]+)/([\d.]+) MB")
_PROZENT = re.compile(r"(\d{1,3}) ?%")


class Angehalten(BaseException):
    """Der Nutzer hat angehalten. BaseException: kein `except Exception` unterwegs verschluckt es."""


def _vram_mb() -> int:
    try:
        import systemprofil
        g = systemprofil.erkennen().haupt_gpu
        return int(g.vram_mb) if g else 0
    except Exception:
        return 0


def _persona() -> str:
    try:
        import persoenlichkeiten
        return persoenlichkeiten.active().name
    except Exception:
        return ""


def _schritt(id_: str, titel: str, ok: bool, text: str, knopf: str = "", wartet: str = "", detail: str = "") -> dict:
    return {"id": id_, "titel": titel, "ok": ok, "text": text, "knopf": knopf, "wartet": wartet, "detail": detail}


def schritte(pruefung: list[dict], persona: str, paket_offen: int, modelle_da: int) -> list[dict]:
    """Der Prüfbericht des Assistenten (wizard.check_all) als sechs Schritte der Seite."""
    p = {s["id"]: s for s in pruefung}
    venv, torch, pakete, sprache = p["venv"], p["torch"], p["pakete"], p["sprachmodell"]
    erst = "" if venv["ok"] else "Erst Schritt 1"
    return [
        _schritt("venv", "🐍 Python und venv", venv["ok"],
                 "Die eigene Umgebung von NemiCLI ist da." if venv["ok"] else
                 "NemiCLI holt ein eigenes Python und legt daneben seine Umgebung an. Am System ändert sich nichts.",
                 "Einrichten", detail=str(venv["info"]) if venv["ok"] else ""),
        _schritt("torch", "🔥 PyTorch", torch["ok"],
                 "Passt zu deinem PC." if torch["ok"] else "Der Rechenmotor für Bilder, Stimme und lokale KI.",
                 "Installieren", erst, str(torch["info"]).split(" – im venv-Fenster")[0]),
        _schritt("pakete", "📦 Pakete", pakete["ok"],
                 "Alle Bausteine sind da." if pakete["ok"] else "Bausteine, die NemiCLI zum Arbeiten braucht.",
                 "Installieren", erst, "" if pakete["ok"] else str(pakete["info"])),
        _schritt("sprache", "💬 KI zum Reden", sprache["ok"],
                 str(sprache["info"]) if sprache["ok"] else "Wähle eine Cloud-KI mit Schlüssel oder ein Modell auf deinem PC.",
                 "Auswählen"),
        _schritt("modelle", "🧠 Modelle", paket_offen == 0,
                 f"{modelle_da} eingerichtet, alles Empfohlene ist da." if paket_offen == 0 else
                 f"{paket_offen} empfohlene fehlen noch. Du findest sie weiter unten.", ""),
        _schritt("persona", "🎭 Persönlichkeit", bool(persona),
                 f"{persona} redet mit dir." if persona else "Wähle, wer mit dir redet.", "Auswählen"),
    ]


def stand() -> dict:
    """Alles für die Seite. Prüft Dateien und Grafikkarte, ändert nichts."""
    import hfladen as H
    import modellkatalog as K
    import wizard
    pruefung = wizard.check_all()
    katalog = K.stand()
    fertig = {t.id for t, da in katalog if da}
    empfohlen = [t.id for t in K.empfohlen(_vram_mb())]
    modelle = [{"id": t.id, "titel": t.titel, "wozu": t.wozu, "da": da, "ladbar": t.ladbar, "empfohlen": t.id in empfohlen,
                "groesse": H.gb(t.groesse) if t.ladbar else "", "bytes": t.groesse, "lizenz": t.lizenz,
                "lizenz_link": t.lizenz_link, "link": t.link, "ziel": str(t.ziel()) if not t.ladbar else ""}
               for t, da in katalog]
    offen = [i for i in empfohlen if i not in fertig]
    liste = schritte(pruefung, _persona(), len(offen), len(fertig))
    basis = [s["id"] for s in liste if s["id"] in BASIS and not s["ok"]]
    torch = next(s for s in pruefung if s["id"] == "torch")
    return {"schritte": liste, "modelle": modelle, "empfohlen": basis + offen,
            "torch_groesse": TORCH_GROESSE["cuda" if "whl/cu" in str(torch.get("befehl")) else "cpu"]}


def grundlage_fehlt() -> bool:
    """Fehlt das venv? Schnelle Prüfung ohne Grafikkarte, für den Start."""
    import uvsetup
    return uvsetup.venv_python() is None


def aufgaben(ids) -> list[str]:
    """Nur bekannte Aufgaben, jede einmal, in der richtigen Reihenfolge: erst die Grundlage, dann Modelle.
    PyTorch und Pakete ziehen ein fehlendes venv nach."""
    import modellkatalog as K
    gewollt = list(dict.fromkeys(str(i) for i in ids or []))
    if ("torch" in gewollt or "pakete" in gewollt) and "venv" not in gewollt and grundlage_fehlt():
        gewollt.append("venv")
    ladbar = {t.id for t in K.KATALOG if t.ladbar}
    return [b for b in BASIS if b in gewollt] + [i for i in gewollt if i in ladbar]


def titel(id_: str) -> str:
    if id_ in BASIS_TITEL:
        return BASIS_TITEL[id_]
    import modellkatalog as K
    t = K.teil(id_)
    return t.titel if t else id_


def anteil_aus(text: str) -> float:
    """Fortschritt 0…1 aus einer Statuszeile („450/1946 MB“, „37 %“), -1 wenn keiner darin steht."""
    if m := _ANTEIL.search(text):
        gesamt = float(m.group(2))
        return min(1.0, float(m.group(1)) / gesamt) if gesamt else -1.0
    if m := _PROZENT.search(text):
        return min(1.0, int(m.group(1)) / 100)
    return -1.0


class Lauf:
    """Arbeitet Aufgaben in einem Thread ab. melden(art, **felder): „einrichten_lauf“ mit dem Stand, am Ende
    „einrichten_ende“. Läuft weiter, wenn das Fenster zugeht; lage() zeigt einem neuen Fenster den Stand."""

    def __init__(self, melden: Callable[..., None], klar: Callable[[BaseException], str] = str):
        self.melden, self.klar = melden, klar
        self.stopp = threading.Event()
        self.neustart = False                  # etwas im venv ist neu: greift erst nach einem Neustart
        self._faden: threading.Thread | None = None
        self._schloss = threading.Lock()
        self._lage: dict | None = None
        self._zuletzt = 0.0

    def laeuft(self) -> bool:
        return self._faden is not None and self._faden.is_alive()

    def lage(self) -> dict | None:
        return dict(self._lage) if self.laeuft() and self._lage else None

    def starten(self, ids) -> bool:
        liste = aufgaben(ids)
        with self._schloss:
            if not liste or self.laeuft():
                return False
            self.stopp.clear()
            self._faden = threading.Thread(target=self._arbeiten, args=(liste,), daemon=True, name="nemi-einrichten")
            self._faden.start()
        return True

    def anhalten(self) -> None:
        self.stopp.set()

    def _zeigen(self, sofort: bool = False, **felder) -> None:
        self._lage = {**(self._lage or {}), **felder}
        jetzt = time.monotonic()
        if sofort or jetzt - self._zuletzt >= TAKT_S:
            self._zuletzt = jetzt
            self.melden("einrichten_lauf", **self._lage)

    def _arbeiten(self, liste: list[str]) -> None:
        import uvsetup
        try:
            with uvsetup.einricht_sperre():          # die Wache startet so lange keinen Scan
                self._abarbeiten(liste)
        except RuntimeError as e:                     # ein anderes Fenster richtet gerade ein
            self._faden = None
            self.melden("einrichten_ende", fertig=[], fehler=self.klar(e), angehalten=False, neustart=self.neustart)

    def _abarbeiten(self, liste: list[str]) -> None:
        fertig, fehler, angehalten = [], "", False
        for nr, id_ in enumerate(liste, 1):
            self._zeigen(True, id=id_, titel=titel(id_), nr=nr, von=len(liste), text="startet …", anteil=-1.0)
            try:
                if self.stopp.is_set():
                    raise Angehalten
                (self._basis if id_ in BASIS else self._modell)(id_)
            except Angehalten:
                angehalten = True
                break
            except Exception as e:
                fehler = f"{titel(id_)}: {self.klar(e)}"
                break
            fertig.append(titel(id_))
            self.neustart = self.neustart or id_ in BASIS
        self._faden = None
        self.melden("einrichten_ende", fertig=fertig, fehler=fehler, angehalten=angehalten, neustart=self.neustart)

    def _basis(self, id_: str) -> None:
        import wizard

        def status(text: str) -> None:
            if self.stopp.is_set():
                raise Angehalten
            self._zeigen(text=text, anteil=anteil_aus(text))
        wizard.erledige(id_, status)

    def _modell(self, id_: str) -> None:
        import hfladen as H
        import modellkatalog as K
        t = K.teil(id_)
        frei = H.frei_auf_platte(t.ziel())
        if frei < t.groesse + PLATZ_RESERVE:
            raise RuntimeError(f"Nicht genug Platz: gebraucht {H.gb(t.groesse)}, frei {H.gb(frei)}.")
        davor, start = 0, [time.monotonic(), 0]
        tempo = [0.0]
        for d in t.dateien:
            def fortschritt(phase: str, erledigt: int, _gesamt: int, d=d, davor=davor) -> None:
                jetzt, summe = time.monotonic(), davor + erledigt
                if jetzt - start[0] >= 1:
                    neu = max(0.0, (summe - start[1]) / (jetzt - start[0]))
                    tempo[0] = neu if not tempo[0] else 0.7 * tempo[0] + 0.3 * neu
                    start[:] = [jetzt, summe]
                text = (f"prüft {d.name}" if phase == "pruefe" else
                        f"{H.gb(summe)} von {H.gb(t.groesse)}" + (f" · {tempo[0] / 1e6:.0f} MB/s" if tempo[0] > 1e5 else ""))
                self._zeigen(text=text, anteil=summe / t.groesse if t.groesse else -1.0)
            try:
                H.laden(d.repo, K.als_hf_datei(d), K.ziel_ordner(t, d), fortschritt, self.stopp, revision=d.revision)
            except H.Abbruch:
                raise Angehalten from None
            davor += d.groesse
