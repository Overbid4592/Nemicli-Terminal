"""control_quick.py – 🎛 Nemi Controllcenter (/control) mit Kopfleiste, Leiste, Startseite und Bereichs-Karten in
Qt Quick (ui/qml/ControlKopf.qml, ControlLeiste.qml, ControlStart.qml, ControlBereich.qml, Bausteine in ui/qml/Steuer).

Alles andere erbt es von control_fenster.ControlFenster: die Fachseiten (Gesundheit, System, Tresor, Hugging Face,
Krea, LoRAs …) bleiben Widgets, Kugel und Geist-Zeiger liegen darüber, ESC hält an, A−/A+ baut neu auf. Die Karten
eines Bereichs baut Python als fertige Ansicht (karte_ansicht); ein Klick meldet nur Befehl und Zusatz zurück.
Rückfall: Config `control_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, QPoint, QRect, QTimer, Signal, Slot
from PySide6.QtWidgets import QVBoxLayout, QWidget

import control_fenster as CF
import design
import quickbasis
from design import FARBE

KOPF_QML, LEISTE_QML, START_QML, BEREICH_QML = ("ControlKopf.qml", "ControlLeiste.qml", "ControlStart.qml",
                                                "ControlBereich.qml")
LEUCHTEN_MS = 2200                     # so lange leuchtet die gesuchte Karte
BLOCK_ROLLEN = ["schluessel", "art", "titel", "satz", "karte", "karten"]


def _schalter(a: dict) -> dict:
    text, an = CF.schalter_text(str(a.get("text") or ""))
    return {"text": text, "an": an, "zusatz": str(a.get("zusatz") or "")}


def _optionen(liste: list[dict]) -> dict:
    """Wenige kurze Optionen als Segment, sonst als Auswahlliste."""
    if not liste:
        return {"art": "", "wahl": []}
    kurz = len(liste) <= CF.SEGMENT_MAX and all(len(CF.option_text(a)) <= CF.SEGMENT_ZEICHEN for a in liste)
    return {"art": "segment" if kurz else "liste",
            "wahl": [{"text": CF.option_text(a), "zusatz": str(a.get("zusatz") or ""),
                      "an": str(a.get("text") or "").rstrip().endswith(CF.SCHALTER_AN)} for a in liste]}


def karte_ansicht(e: dict, zeichen_vorgabe: str = "⌘", offen: bool = False, ergebnis: tuple[str, str] = ("", "rand"),
                  leuchten: bool = False) -> dict:
    """Ein Befehl als fertige Karte für QML – dieselbe Ordnung wie control_fenster.Karte: im Kopf ein Schalter,
    eine Auswahl, „Ausführen“ oder „nur im Terminal“; aufgeklappt die übrigen Schalter, Knöpfe, Eingaben, Hilfe."""
    t = CF.eintraege_ordnen(e)
    zeichen, titel, text = CF.karten_kopf(e, zeichen_vorgabe)
    name = str(e.get("name") or "")
    nur_stand = all(not a.get("zusatz") for a in t["aktionen"])
    if name in CF.NUR_TERMINAL:
        kopf = "terminal"
    elif len(t["schalter"]) == 1 and not (t["optionen"] or t["eingaben"] or t["links"]) and nur_stand:
        kopf = "schalter"
    elif t["optionen"] and not t["schalter"]:
        kopf = "optionen"
    elif not e.get("auswahl"):
        kopf = "knopf"
    else:
        kopf = ""
    return {
        "name": name, "zeichen": zeichen, "titel": titel, "text": text,
        "gesperrt": bool(e.get("gesperrt")), "favorit": bool(e.get("favorit")),
        "offen": offen, "leuchten": leuchten, "kopf": kopf,
        "kopf_schalter": _schalter(t["schalter"][0]) if kopf == "schalter" else {},
        "schalter": [] if kopf == "schalter" else [_schalter(a) for a in t["schalter"]],
        "optionen": _optionen(t["optionen"]),
        "aktionen": [{"text": str(a.get("text") or "").strip() or "Stand zeigen",
                      "tipp": f"{name} {a.get('zusatz', '')}".strip(), "zusatz": str(a.get("zusatz") or "")}
                     for a in t["aktionen"]],
        "links": [{"text": f"{str(a.get('text') or '').strip()}  ›", "ziel": str(a["ziel"])} for a in t["links"]],
        "eingaben": [{"nr": i, "text": str(a.get("text") or "").strip(),
                      "frage": str(a.get("frage") or a.get("text") or "Angabe")} for i, a in enumerate(t["eingaben"])],
        "selbst": (f"Selbst eingeben – {e.get('aufruf', '')}"
                   if name not in CF.NUR_TERMINAL and e.get("aufruf", name) != name else ""),
        "lang": str(e.get("lang") or ""),
        "ergebnis": ergebnis[0], "ergebnis_farbe": ergebnis[1] if ergebnis[1] in FARBE else "rand",
    }


def bereich_ordnen(befehle: list[tuple[str, bool]], nach_name: dict[str, dict]) -> tuple[list, list, int]:
    """(Einstellungen, reine Befehle, Anzahl) wie control_fenster.BereichSeite: ein Sammelbefehl mit Unterbefehlen
    wird zum Abschnitt, Befehle mit Bedienung zu Karten, reine Befehle ins Raster dahinter."""
    reihe = [(nach_name[b], unter) for b, unter in befehle if b in nach_name]
    einstellungen: list = []
    rein: list = []
    i = 0
    while i < len(reihe):
        e = reihe[i][0]
        kinder = []
        while i + 1 < len(reihe) and reihe[i + 1][1]:
            kinder.append(reihe[i + 1][0])
            i += 1
        if kinder:
            einstellungen.append(("abschnitt", e, kinder))
        elif CF._hat_bedienung(e):
            einstellungen.append(("karte", e, []))
        else:
            rein.append(e)
        i += 1
    return einstellungen, rein, len(reihe)


def _block(art: str, schluessel: str, titel: str = "", satz: str = "", karte: dict | None = None,
           karten: list | None = None) -> dict:
    return {"schluessel": schluessel, "art": art, "titel": titel, "satz": satz, "karte": karte or {},
            "karten": karten or []}


class SuchFeld(QObject):
    """Die Suche im Kopf mit den Aufrufen eines QLineEdit, die ControlFenster braucht; das Feld selbst ist QML."""

    textChanged = Signal(str)
    neu = Signal(str)                  # Text von Python aus gesetzt -> ins QML-Feld
    fokusWunsch = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = ""
        self.teil = None

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802 – Name wie QLineEdit
        if text != self._text:
            self._text = text
            self.neu.emit(text)
            self.textChanged.emit(text)

    def von_qml(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self.textChanged.emit(text)

    def setFocus(self) -> None:  # noqa: N802
        if self.teil is not None:
            self.teil.ansicht.setFocus()
        self.fokusWunsch.emit()

    def selectAll(self) -> None:  # noqa: N802 – markiert QML beim Fokus selbst
        pass


class Bruecke(QObject):
    kopfGeaendert = Signal()
    leisteGeaendert = Signal()
    auswahlGeaendert = Signal()
    startGeaendert = Signal()
    lageGeaendert = Signal()
    kachelnGeaendert = Signal()
    werteGeaendert = Signal()
    bereichGeaendert = Signal()
    sucheNeu = Signal(str)
    sucheFokus = Signal()
    startFokus = Signal()
    karteZeigen = Signal(int)

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self.zeilen: list[dict] = []
        self._auswahl = ""
        self.gruss = "Hallo! Frag mich alles rund um deine Einstellungen."
        self.bereich_kopf: dict = {}
        self.bloecke = quickbasis.ListenModell(BLOCK_ROLLEN, self)

    # -- Eigenschaften für QML -----------------------------------------------------------
    def _kopf(self) -> dict:
        return {"px": design.px("control"), "kleiner": design.px("control") > CF.SCHRIFT_MIN,
                "groesser": design.px("control") < CF.SCHRIFT_MAX}

    def _start(self) -> dict:
        return {"gruss": self.gruss,
                "auftraege": [{"nr": i, "zeichen": z, "text": t, "tipp": a} for i, (z, t, a) in enumerate(CF.AUFTRAEGE)]}

    def _lage(self) -> dict:
        f = self.fenster
        rest = len(f.lage["punkte"]) - CF.LAGE_ZEILEN
        return {**f.lage, "punkte": [{"nr": i, **p} for i, p in enumerate(f.lage["punkte"][:CF.LAGE_ZEILEN])],
                "mehr": f"und {rest} weitere unter Gesundheit" if rest > 0 else "", "meldung": f.lage_meldung,
                "arbeitet": bool(f._behebt)}

    kopf = Property("QVariant", _kopf, notify=kopfGeaendert)
    leiste = Property("QVariant", lambda self: self.zeilen, notify=leisteGeaendert)
    auswahl = Property(str, lambda self: self._auswahl, notify=auswahlGeaendert)
    start = Property("QVariant", _start, notify=startGeaendert)
    lage = Property("QVariant", _lage, notify=lageGeaendert)
    kacheln = Property("QVariant", lambda self: self.fenster.start_kacheln, notify=kachelnGeaendert)
    werte = Property("QVariant", lambda self: self.fenster.start_werte, notify=werteGeaendert)
    fakten = Property("QVariant", lambda self: self.fenster.start_fakten, notify=werteGeaendert)
    bereich = Property("QVariant", lambda self: self.bereich_kopf, notify=bereichGeaendert)
    bloeckeModell = Property(QObject, lambda self: self.bloecke, constant=True)

    def leiste_setzen(self, zeilen: list[dict]) -> None:
        self.zeilen = zeilen
        self.leisteGeaendert.emit()

    def auswahl_setzen(self, kennung: str) -> None:
        if kennung != self._auswahl:
            self._auswahl = kennung
            self.auswahlGeaendert.emit()

    def gruss_setzen(self, text: str) -> None:
        self.gruss = text
        self.startGeaendert.emit()

    # -- Kopf ----------------------------------------------------------------------------
    @Slot(str)
    def suchen(self, text: str) -> None:
        self.fenster.suche.von_qml(text)

    @Slot(int)
    def schrift(self, richtung: int) -> None:
        self.fenster.schrift_aendern(CF.SCHRIFT_SCHRITT if richtung > 0 else -CF.SCHRIFT_SCHRITT)

    # -- Leiste und Start ----------------------------------------------------------------
    @Slot(str)
    def waehlen(self, kennung: str) -> None:
        if any(z["id"] == kennung for z in self.zeilen):
            self.fenster._leiste_klick(kennung)

    @Slot(str)
    def kachel(self, kennung: str) -> None:
        if any(k["id"] == kennung for k in self.fenster.start_kacheln):
            self.fenster.nutzer_waehlt(kennung)

    @Slot(int)
    def beheben(self, nr: int) -> None:
        self.fenster.beheben(nr)

    @Slot(int)
    def fakt(self, nr: int) -> None:
        if 0 <= nr < len(self.fenster.start_fakten):
            self.fenster.nutzer_waehlt(self.fenster.start_fakten[nr]["seite"])

    @Slot()
    def gesundheit(self) -> None:
        self.fenster.nutzer_waehlt("gesundheit")

    @Slot(str)
    def fragen(self, text: str) -> None:
        if text.strip():
            self.fenster.erste_frage(text.strip())

    @Slot(int)
    def auftrag(self, nr: int) -> None:
        if 0 <= nr < len(CF.AUFTRAEGE):
            _z, text, auftrag = CF.AUFTRAEGE[nr]
            self.fenster.erste_frage(auftrag, text)

    # -- Bereich -------------------------------------------------------------------------
    @Slot()
    def bereichFragen(self) -> None:  # noqa: N802 – Name in QML
        self.fenster.bereich.fragen()

    @Slot(str)
    def umklappen(self, name: str) -> None:
        self.fenster.bereich.umklappen(name)

    @Slot(str, str)
    def los(self, name: str, zusatz: str) -> None:
        self.fenster.bereich.los(name, zusatz)

    @Slot(str, int, str)
    def eingabe(self, name: str, nr: int, wert: str) -> None:
        self.fenster.bereich.eingabe(name, nr, wert)

    @Slot(str, str)
    def link(self, name: str, ziel: str) -> None:
        self.fenster.bereich.link(name, ziel)

    @Slot(str)
    def favorit(self, name: str) -> None:
        self.fenster.bereich.favorit(name)

    @Slot(str)
    def karteFragen(self, name: str) -> None:  # noqa: N802
        self.fenster.bereich.karte_fragen(name)

    @Slot(str)
    def springen(self, seite: str) -> None:
        if any(s == seite for s, _t in self.fenster.bereich.spruenge):
            self.fenster.nutzer_waehlt(seite)


class QuickTeil(QWidget):
    """Ein QML-Teil des Controllcenters als Widget (Kontext `control` = die Brücke)."""

    def __init__(self, datei: str, bruecke: Bruecke, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.bruecke = bruecke
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / datei, {"control": bruecke}, self)
        lay.addWidget(self.ansicht)

    def _wurzel_punkt(self, funktion: str, *argumente) -> QRect | None:
        """Ruft eine Lage-Funktion der QML-Wurzel auf; Rechteck in Widget-Koordinaten oder None."""
        wurzel = self.ansicht.rootObject()
        if wurzel is None:
            return None
        try:
            r = getattr(wurzel, funktion)(*argumente)
            r = r.toVariant() if hasattr(r, "toVariant") else r
            x, y, b, h = (r.x(), r.y(), r.width(), r.height()) if hasattr(r, "x") else (r["x"], r["y"], r["width"],
                                                                                        r["height"])
        except Exception:
            return None
        if b <= 0 or h <= 0:
            return None
        return QRect(int(x), int(y), int(b), int(h))


class StartQuick(QuickTeil):
    """Startseite: Gruß, großes Eingabefeld (fliegt als Kugel davon), Aufträge, Schnellzugriff."""

    def __init__(self, bruecke: Bruecke):
        super().__init__(START_QML, bruecke)
        self._stand = (None, None, None)

    def setzen(self, lage: dict, meldung: str, kacheln: list[dict], fakten: list[dict], werte: dict) -> None:
        """Meldet nur, was sich geändert hat – neue Kacheln blenden sich sonst jedes Mal neu ein."""
        b = self.bruecke
        neu = ((lage, meldung, b.fenster._behebt), kacheln, (fakten, werte))
        for alt, jetzt, signal in zip(self._stand, neu, (b.lageGeaendert, b.kachelnGeaendert, b.werteGeaendert)):
            if alt != jetzt:
                signal.emit()
        self._stand = neu

    def gruss_setzen(self, name: str) -> None:
        self.bruecke.gruss_setzen(f"Hallo, ich bin {name}! Frag mich alles rund um deine Einstellungen.")

    def fokus(self) -> None:
        self.ansicht.setFocus()
        self.bruecke.startFokus.emit()

    def pille_bild(self):
        if not self.isVisible():
            return None
        r = self._wurzel_punkt("pillenRahmen")
        if r is None:
            return None
        bild = self.ansicht.grab(r)
        if bild.isNull():
            return None
        return bild, QRect(self.ansicht.mapTo(self.window(), r.topLeft()), r.size())


class BereichQuick(QuickTeil):
    """Ein Bereich (Thema, Häufig genutzt, Suche) als Karten – dieselben Aufrufe wie control_fenster.BereichSeite."""

    def __init__(self, fenster, bruecke: Bruecke):
        super().__init__(BEREICH_QML, bruecke)
        self.fenster = fenster
        self.kennung = self.titel = self.satz = self.fokus = ""
        self.befehle: list[tuple[str, bool]] = []
        self.eintraege: dict[str, dict] = {}
        self.offen: set[str] = set()
        self.ergebnisse: dict[str, tuple[str, str]] = {}
        self.leuchtet = ""
        self.zeichen = "⌘"
        self.spruenge: list[tuple[str, str]] = []          # Suche: Treffer auf Einstellungsseiten (Seite, Titel)
        self._glimmen = QTimer(self)
        self._glimmen.setSingleShot(True)
        self._glimmen.setInterval(LEUCHTEN_MS)
        self._glimmen.timeout.connect(self._verglimmen)

    # -- Aufrufe von ControlFenster ------------------------------------------------------
    def laden(self, kennung: str, titel: str, satz: str, befehle: list[tuple[str, bool]], fokus: str = "") -> None:
        neu = kennung != self.kennung or [b for b, _ in befehle] != [b for b, _ in self.befehle]
        self.kennung, self.befehle, self.fokus = kennung, befehle, fokus
        if neu:
            self.eintraege, self.offen, self.ergebnisse, self.leuchtet = {}, set(), {}, ""
            self._kopf(titel, satz)
            warten = ([_block("leer", "leer", "⏳ Einstellungen werden gelesen …" if befehle
                              else "Hier ist noch nichts.")] if befehle or not self.spruenge else [])
            self.bruecke.bloecke.setzen(self._sprung_bloecke() + warten)
        elif fokus:
            self._fokus()
        if befehle:
            self.fenster.senden({"op": "bereich", "id": kennung, "befehle": [b for b, _ in befehle]})

    def setzen(self, kennung: str, eintraege: list[dict]) -> None:
        if kennung != self.kennung:
            return
        nach_name = {str(e.get("name")): dict(e) for e in eintraege if isinstance(e, dict)}
        for e in list(nach_name.values()):                 # Verweise im Sammelbefehl benennen die Unterbefehle
            for a in e.get("auswahl") or []:
                ziel = a.get("ziel") if isinstance(a, dict) else None
                if ziel in nach_name and not nach_name[ziel].get("_titel"):
                    nach_name[ziel]["_titel"] = str(a.get("text") or "").strip()
        self.eintraege = nach_name
        self._zeigen()
        self._fokus()

    def eintrag(self, e: dict) -> bool:
        name = str(e.get("name") or "")
        alt = self.eintraege.get(name)
        if alt is None:
            return False
        neu = dict(e)
        if alt.get("_titel") and not neu.get("_titel"):
            neu["_titel"] = alt["_titel"]
        self.eintraege[name] = neu
        self._zeigen()
        return True

    def ergebnis(self, befehl: str, text: str, farbe: str) -> bool:
        if befehl not in self.eintraege:
            return False
        self.ergebnisse[befehl] = (text, farbe if farbe in FARBE else "rand")
        if text:
            self.offen.add(befehl)
        self._zeigen()
        return True

    # -- Ansicht -------------------------------------------------------------------------
    def _kopf(self, titel: str, satz: str) -> None:
        self.titel, self.satz = titel, satz
        self.zeichen = next(iter(CF._EMOJI.findall(titel)), "⌘")
        rein = CF._EMOJI.sub("", titel).strip()
        self.bruecke.bereich_kopf = {"pfad": f"Controllcenter  ›  {rein}", "titel": titel, "satz": satz,
                                     "frag": f"Frag {self.fenster.nemi.name or 'die KI'} dazu"}
        self.bruecke.bereichGeaendert.emit()

    def _karte(self, e: dict) -> dict:
        name = str(e.get("name") or "")
        return karte_ansicht(e, self.zeichen, name in self.offen, self.ergebnisse.get(name, ("", "rand")),
                             name == self.leuchtet)

    def _sprung_bloecke(self) -> list[dict]:
        if not self.spruenge:
            return []
        return [_block("ueberschrift", "sprung_kopf", "Einstellungen")] + [
            _block("sprung", f"sprung:{seite}:{titel}", titel, seite) for seite, titel in self.spruenge]

    def bloecke(self) -> list[dict]:
        einstellungen, rein, anzahl = bereich_ordnen(self.befehle, self.eintraege)
        raus: list[dict] = self._sprung_bloecke()
        for art, e, kinder in einstellungen:
            if art == "abschnitt":
                zeichen, titel, text = CF.karten_kopf(e, self.zeichen)
                mit_karte = CF._hat_bedienung(e) or not CF.eintraege_ordnen(e)["links"]
                raus.append(_block("abschnitt", f"abschnitt:{e.get('name')}", f"{zeichen}  {titel}",
                                   "" if mit_karte else text))
                if mit_karte:
                    raus.append(_block("karte", f"karte:{e.get('name')}", karte=self._karte(e)))
                for k in kinder:
                    raus.append(_block("karte", f"karte:{k.get('name')}", karte=self._karte(k)))
            else:
                raus.append(_block("karte", f"karte:{e.get('name')}", karte=self._karte(e)))
        if rein:
            raus.append(_block("ueberschrift", "ueberschrift", "Befehle in diesem Bereich" if einstellungen
                               else "Befehle"))
            for i in range(0, len(rein), 2):
                paar = rein[i:i + 2]
                raus.append(_block("raster", "raster:" + "|".join(str(e.get("name")) for e in paar),
                                   karten=[self._karte(e) for e in paar]))
        if not anzahl and not self.spruenge:
            raus.append(_block("leer", "leer", "Keine Befehle gefunden."))
        return raus

    def _zeigen(self) -> None:
        self.bruecke.bloecke.angleichen(self.bloecke(), "schluessel")

    def _fokus(self) -> None:
        if self.fokus not in self.eintraege:
            return
        self.offen.add(self.fokus)
        self.leuchtet = self.fokus
        self._glimmen.start()
        self._zeigen()
        for i, b in enumerate(self.bruecke.bloecke._zeilen):
            if b["karte"].get("name") == self.fokus or any(k.get("name") == self.fokus for k in b["karten"]):
                self.bruecke.karteZeigen.emit(i)
                break

    def _verglimmen(self) -> None:
        self.leuchtet = ""
        self._zeigen()

    # -- Klicks aus QML (nur Befehle dieses Bereichs) ------------------------------------
    def umklappen(self, name: str) -> None:
        if name in self.eintraege:
            self.offen ^= {name}
            self._zeigen()

    def los(self, name: str, zusatz: str) -> None:
        if name not in self.eintraege:
            return
        self.ergebnis(name, f"⏳ {name} {zusatz}".strip(), "lila")
        self.fenster.ausfuehren(name, zusatz)

    def eingabe(self, name: str, nr: int, wert: str) -> None:
        eingaben = CF.eintraege_ordnen(self.eintraege.get(name) or {})["eingaben"]
        wert = " ".join(str(wert).split())
        if 0 <= nr < len(eingaben) and wert:
            self.los(name, str(eingaben[nr].get("zusatz") or "").replace("{}", wert))

    def link(self, name: str, ziel: str) -> None:
        links = CF.eintraege_ordnen(self.eintraege.get(name) or {})["links"]
        if any(a.get("ziel") == ziel for a in links):
            self.fenster.waehlen_id(f"befehl:{ziel}")

    def favorit(self, name: str) -> None:
        if (e := self.eintraege.get(name)) is not None:
            self.fenster.senden({"op": "favorit", "befehl": name, "an": not e.get("favorit")})

    def karte_fragen(self, name: str) -> None:
        if name in self.eintraege:
            self.fenster.erste_frage(f"Erkläre mir {name} einfach: wofür ist das, und was bewirken die Knöpfe?",
                                     f"💬 {name}")

    def fragen(self) -> None:
        rein = CF._EMOJI.sub("", self.titel).strip()
        if rein:
            self.fenster.erste_frage(f"Erkläre mir kurz den Bereich „{rein}“: was kann ich hier einstellen und was "
                                     "lohnt sich?", f"💬 {rein}")


class ControlQuick(CF.ControlFenster):
    """Nemi Controllcenter mit Kopf, Leiste, Start und Bereichs-Karten in Qt Quick."""

    def _bruecke(self) -> Bruecke:
        if not hasattr(self, "bruecke"):
            self.warnungen: list[str] = []
            self.bruecke = Bruecke(self)
        return self.bruecke

    def _teil(self, teil: QuickTeil) -> QuickTeil:
        self.warnungen += teil.warnungen
        return teil

    def _kopf_bauen(self) -> QWidget:
        self.suche = SuchFeld(self)
        self.suche.textChanged.connect(self._filtern)
        self._such_uhr = QTimer(self)
        self._such_uhr.setSingleShot(True)
        self._such_uhr.setInterval(300)
        self._such_uhr.timeout.connect(self._suchen)
        b = self._bruecke()
        self.suche.neu.connect(b.sucheNeu)
        self.suche.fokusWunsch.connect(b.sucheFokus)
        self.kopf = self._teil(QuickTeil(KOPF_QML, b, self))
        self.kopf.setFixedHeight(round(64 * design.faktor()))
        self.suche.teil = self.kopf
        return self.kopf

    def _leiste_bauen(self) -> QWidget:
        self.leiste = self._teil(QuickTeil(LEISTE_QML, self._bruecke(), self))
        self.leiste.setFixedWidth(min(380, max(260, round(254 * design.faktor()))))
        return self.leiste

    def _start_bauen(self) -> QWidget:
        return self._teil(StartQuick(self._bruecke()))

    def _bereich_bauen(self) -> QWidget:
        return self._teil(BereichQuick(self, self._bruecke()))

    # -- Leiste --------------------------------------------------------------------------
    def _leiste_fuellen(self, reihen: list) -> None:
        zeilen = []
        for titel, eintraege in reihen:
            if not eintraege:
                continue
            zeilen.append({"art": "gruppe", "id": f"gruppe:{titel}", "text": titel, "zahl": 0})
            for kennung, text, zahl in eintraege:
                zeilen.append({"art": "ast" if kennung in self.bereich_daten else "seite", "id": kennung,
                               "text": text, "zahl": zahl})
        self.bruecke.leiste_setzen(zeilen)

    def _item(self, kennung: str) -> dict | None:
        """Eintrag der Leiste – für „befehl:/x“ der Bereich, in dem der Befehl steht."""
        kennung = self._eintrag_id(kennung)
        return next((z for z in self.bruecke.zeilen if z["id"] == kennung and z["art"] != "gruppe"), None)

    def _markieren(self, kennung: str) -> None:
        z = self._item(kennung)
        self.bruecke.auswahl_setzen(z["id"] if z else "")

    def _leiste_punkt(self, kennung: str) -> QPoint | None:
        z = self._item(kennung)
        if z is None:
            return None
        r = self.leiste._wurzel_punkt("zielRahmen", z["id"])
        if r is None:
            return None
        return self.leiste.ansicht.mapTo(self, r.center() + QPoint(-40, -6))


def starten() -> int:
    design.flaeche_setzen("control")         # eigene Schriftgröße (A−/A+, auch /schriftgröße control)
    app = CF.app_vorbereiten("NemiCLI.Control")
    leitung = CF._leitung()
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("control_fenster_alt"):
        try:
            neu = ControlQuick(None)
            if neu.warnungen:
                quickbasis.vermerken("Control: Qt-Quick-Fenster nicht geladen, bisheriges: "
                                     + " | ".join(neu.warnungen)[:800])
                neu.deleteLater()
            else:
                if leitung is not None:
                    neu.verbinden(leitung)
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"Control: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = CF.ControlFenster(leitung)
    CF._OFFEN[:] = [fenster]
    import fensterlage
    fensterlage.anwenden(fenster, CF.LAGE_NAME)
    CF._dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()
