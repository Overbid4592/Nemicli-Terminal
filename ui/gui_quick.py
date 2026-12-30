"""gui_quick.py – NemiCLI-Fenster (/gui) mit Seitenleiste, Kopf, Begrüßung und den Seiten Galerie,
Skills, Persönlichkeiten und Einstellungen in Qt Quick (ui/qml/GuiLeiste.qml, GuiKopf.qml, GuiGruss.qml,
GuiVorschlaege.qml, GuiSeiten.qml).

Der Chatverlauf bleibt aus gui_fenster: Antworten sind Markdown aus dem Modell, das Markdown (QTextBrowser) ohne HTML
und ohne nachgeladene Ressourcen setzt; dazu die Eingabe mit Anhängen, Nachfragen, Fortschritt und Web-Karten.
Python reicht fertige Ansichten hinein, ein Klick meldet nur eine Kennung zurück, die hier gegen die gezeigten Daten
geprüft wird. Rückfall: Config `gui_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import html
import math
import random
import re
import time
import weakref
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import Property, QByteArray, QObject, QPoint, QPointF, QRectF, QSize, Qt, QUrl, Signal, Slot
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QFont, QKeySequence, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient, QShortcut, QTextCharFormat, QTextFormat)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QSizePolicy,
                               QTextBrowser, QVBoxLayout, QWidget)

import design
import gui_fenster as GF
import karte
import quickbasis

LEISTE_QML, KOPF_QML, GRUSS_QML, VORSCHLAEGE_QML, SEITEN_QML = (
    "GuiLeiste.qml", "GuiKopf.qml", "GuiGruss.qml", "GuiVorschlaege.qml", "GuiSeiten.qml")
SEITEN = ("chat", "galerie", "skills", "personas", "einstellungen")
OEFFNEN = ("musik", "charaktere", "apps")
_LOKALES_BILD = re.compile(r"^[A-Za-z]:[\\/]")          # nur Laufwerkspfade: ein Netzpfad löst eine Anmeldung aus


def _buchstabe(name: str, vorgabe: str = "N") -> str:
    return (name.strip() or vorgabe)[:1].upper()


def _bild_daten(b) -> tuple[str, int]:
    """Profilbild aus Zustand oder Ereignis: (Pfad, Änderungszeit); leer, wenn die Datei fehlt."""
    if not isinstance(b, dict):
        return "", 0
    pfad = str(b.get("pfad") or "")
    try:
        stand = int(b.get("stand") or 0)
    except (TypeError, ValueError):
        stand = 0
    return (pfad, stand) if pfad and Path(pfad).is_file() else ("", 0)


KONTEXT_GELB, KONTEXT_ROT = 0.6, 0.85              # ab diesem Anteil wird der Kontext-Balken gelb bzw. rot


def _tausend(n: int) -> str:
    return (f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "k") if n >= 1000 else str(n)


def _kontext_anzeige(genutzt, gesamt) -> dict:
    """Kontext-Balken der Kopfzeile wie im Terminal: Füllstand, „12.4k / 200k“, Ampelfarbe."""
    try:
        genutzt, gesamt = max(0, int(genutzt or 0)), max(0, int(gesamt or 0))
    except (TypeError, ValueError):
        genutzt = gesamt = 0
    if not gesamt:
        return {"an": False, "anteil": 0.0, "text": "", "farbe": "", "tipp": ""}
    anteil = min(1.0, genutzt / gesamt)
    farbname = "fehler" if anteil >= KONTEXT_ROT else "warn" if anteil >= KONTEXT_GELB else "ok"
    return {"an": True, "anteil": anteil, "text": f"{_tausend(genutzt)} / {_tausend(gesamt)}",
            "farbe": design.FARBE[farbname],
            "tipp": f"Kontext: {genutzt:,} von {gesamt:,} Token belegt ({anteil:.0%}) – so viel vom Gespräch "
                    "hat das Modell gerade im Kopf. /compact fasst zusammen.".replace(",", ".")}


def _bild_url(pfad: str, stand: int) -> str:
    """Datei-URL fürs QML; die Änderungszeit hängt an, damit ein neu gemaltes Bild nicht aus dem Bildspeicher kommt."""
    return f"{QUrl.fromLocalFile(pfad).toString()}?v={stand}" if pfad else ""


def _gruppe(wann: str, heute: date) -> str:
    """Gruppe der Chatliste nach dem letzten Stand (JJJJ-MM-TT …)."""
    try:
        tage = (heute - datetime.strptime(str(wann)[:10], "%Y-%m-%d").date()).days
    except ValueError:
        return "Älter"
    if tage <= 0:
        return "Heute"
    if tage == 1:
        return "Gestern"
    return "Letzte 7 Tage" if tage <= 7 else "Letzte 30 Tage" if tage <= 30 else "Älter"


def chat_liste(chats: list, aktuell, suche: str = "", heute: date | None = None) -> list[dict]:
    """Zeilen der Seitenleiste: Gruppenkopf, dann ihre Chats (Eingabe: neueste zuerst). `suche` filtert Titel."""
    heute = heute or date.today()
    suche = suche.strip().casefold()
    zeilen: list[dict] = []
    gruppe = None
    for c in chats:
        if not isinstance(c, dict) or not isinstance(c.get("id"), int):
            continue
        titel = str(c.get("titel") or "").strip() or f"Chat {c['id']}"
        if suche and suche not in titel.casefold():
            continue
        g = _gruppe(str(c.get("wann") or ""), heute)
        if g != gruppe:
            zeilen.append({"art": "gruppe", "text": g, "id": -1, "aktiv": False})
            gruppe = g
        zeilen.append({"art": "chat", "text": titel, "id": c["id"], "aktiv": c["id"] == aktuell})
    return zeilen


# -- Einstellungsseite: Bereiche links, Zeilen rechts ---------------------------------------
# Arten einer Zeile: kipp (An/Aus), wahl (wenige kurze Optionen), liste (Aufklappliste), zahl, text, info, knopf.
_ZEILE_LEER = {"id": "", "art": "", "titel": "", "hilfe": "", "optionen": [], "an": False, "wert_text": "",
               "wert_feld": "", "einheit": "", "vorgabe_text": "", "geaendert": False, "knopf_text": ""}
WAHL_ZEICHEN_MAX = 44                                  # mehr Text als Knöpfe nebeneinander: Aufklappliste


def ohne_zeichen(text) -> str:
    """Titel ohne führendes Symbol: „🔊 Stimme“ → „Stimme“."""
    s = str(text or "").strip()
    kopf, _, rest = s.partition(" ")
    return rest.strip() if rest.strip() and not any(c.isalnum() for c in kopf) else s


def zahl_text(wert) -> str:
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return ""
    return f"{wert:g}".replace(".", ",")


def befehl_zeile(e: dict) -> dict:
    befehl, titel = str(e.get("befehl") or ""), str(e.get("titel") or "")
    optionen = [{"wert": str(o.get("wert")), "text": str(o.get("text") or o.get("wert")), "aktiv": bool(o.get("aktiv")),
                 "tipp": f"{befehl} {o.get('wert')}"} for o in e.get("optionen") or [] if isinstance(o, dict)]
    texte = [o["text"].casefold() for o in optionen]
    z = {**_ZEILE_LEER, "id": f"b:{befehl}:{titel}", "titel": ohne_zeichen(titel),
         "hilfe": str(e.get("erklaerung") or ""), "befehl": befehl, "optionen": optionen}
    if sorted(texte) == ["an", "aus"]:
        z.update(art="kipp", an=optionen[texte.index("an")]["aktiv"])
    elif len(optionen) <= 4 and sum(len(o["text"]) for o in optionen) <= WAHL_ZEICHEN_MAX:
        z["art"] = "wahl"
    else:
        z.update(art="liste", wert_text=next((o["text"] for o in optionen if o["aktiv"]), "Wählen …"))
    return z


def kz_zeile(seite: str, f: dict) -> dict | None:
    """Ein Feld einer Controllcenter-Seite (kontrollzentrum.einstell_daten) als Zeile."""
    art, schluessel = f.get("art"), str(f.get("schluessel") or "")
    z = {**_ZEILE_LEER, "id": f"k:{seite}:{schluessel or f.get('titel')}", "titel": str(f.get("titel") or ""),
         "hilfe": str(f.get("hilfe") or ""), "seite": seite, "schluessel": schluessel}
    if art == "schalter":
        z.update(art="kipp", an=bool(f.get("wert")))
    elif art in ("zahl", "komma", "regler"):
        vorgabe = f.get("vorgabe")
        z.update(art="zahl", wert_feld=zahl_text(f.get("wert")), einheit=str(f.get("einheit") or ""),
                 vorgabe_text=f"Vorgabe {zahl_text(vorgabe)}" if vorgabe is not None else "Vorgabe",
                 geaendert=bool(f.get("geaendert")), lo=f.get("lo"), hi=f.get("hi"))
    elif art == "text":
        z.update(art="text", wert_feld=str(f.get("wert") or ""), vorgabe_text=str(f.get("vorgabe") or ""),
                 geaendert=bool(f.get("geaendert")), hi=f.get("hi") or 200)
    elif art == "auswahl":
        z["optionen"] = [{"wert": str(w), "text": str(t), "aktiv": w == f.get("wert"), "tipp": str(t)}
                         for w, t in f.get("optionen") or []]
        if sum(len(o["text"]) for o in z["optionen"]) <= WAHL_ZEICHEN_MAX and len(z["optionen"]) <= 4:
            z["art"] = "wahl"
        else:
            z.update(art="liste", wert_text=next((o["text"] for o in z["optionen"] if o["aktiv"]), "Wählen …"))
    elif art == "info":
        z.update(art="info", wert_text=str(f.get("wert") or ""))
    elif art == "knopf":
        z.update(art="knopf", knopf_text=str(f.get("vorgabe") or "Ausführen"))
    else:
        return None
    return z


def einstell_bereiche(eintraege: list, gruppen: list, seiten: list) -> list[dict]:
    """Bereiche der Seite: je Gruppe die Befehls-Einstellungen (Allgemein, Für Profis) und ihre Controllcenter-
    Seiten. Einträge ohne bekannte Gruppe landen in „Weitere“."""
    gruppen = [g for g in gruppen or [] if isinstance(g, dict) and g.get("id")]
    bekannt = {g["id"] for g in gruppen}
    eintraege = [e for e in eintraege or [] if isinstance(e, dict)]
    if any(e.get("gruppe") not in bekannt for e in eintraege):
        gruppen = [*gruppen, {"id": "", "titel": "Weitere" if gruppen else "Allgemein", "ikon": "sliders",
                              "satz": "", "seiten": []}]
    seiten_von = {s.get("id"): s for s in seiten or [] if isinstance(s, dict)}
    bereiche = []
    for g in gruppen:
        gid = g["id"]
        eigene = [e for e in eintraege if (e.get("gruppe") if e.get("gruppe") in bekannt else "") == gid]
        abschnitte = []
        for titel, profi in (("Allgemein", False), ("Für Profis", True)):
            zeilen = [befehl_zeile(e) for e in eigene if (e.get("bereich") == "profi") == profi]
            if zeilen:
                abschnitte.append({"titel": titel, "zeilen": zeilen})
        kennungen = [k for k in g.get("seiten") or [] if k in seiten_von]
        for k in kennungen:
            s = seiten_von[k]
            for a in s.get("abschnitte") or []:
                zeilen = [z for f in a.get("felder") or [] if isinstance(f, dict) and (z := kz_zeile(k, f))]
                if zeilen:
                    titel = str(a.get("titel") or "")
                    if len(kennungen) > 1:
                        titel = f"{ohne_zeichen(s.get('titel'))} · {titel}"
                    abschnitte.append({"titel": titel, "zeilen": zeilen})
        if abschnitte:
            bereiche.append({"id": gid, "titel": str(g.get("titel") or ""), "ikon": str(g.get("ikon") or "sliders"),
                             "satz": str(g.get("satz") or ""), "abschnitte": abschnitte})
    return bereiche


def einstell_suche(bereiche: list[dict], suche: str) -> list[dict]:
    """Zeilen, deren Titel, Erklärung, Abschnitt, Bereich oder Optionen den Suchtext enthalten."""
    s = suche.strip().casefold()
    treffer = []
    for b in bereiche:
        for a in b["abschnitte"]:
            zeilen = [z for z in a["zeilen"] if s in " ".join(
                [b["titel"], a["titel"], z["titel"], z["hilfe"], *(o["text"] for o in z["optionen"])]).casefold()]
            if zeilen:
                treffer.append({"titel": f"{b['titel']} › {a['titel']}", "zeilen": zeilen})
    return treffer


class Bruecke(QObject):
    leisteGeaendert = Signal()
    seiteGeaendert = Signal()
    kopfGeaendert = Signal()
    grussGeaendert = Signal()
    galerieGeaendert = Signal()
    skillsGeaendert = Signal()
    personasGeaendert = Signal()
    einstellungenGeaendert = Signal()
    chatsGeaendert = Signal()
    modelleGeaendert = Signal()
    sucheFokus = Signal()

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self._leiste = {"name": "NemiCLI", "buchstabe": "N", "modell": "", "offen": True,
                        "nutzer": "Du", "nutzer_buchstabe": "D", "bild": ""}
        self._chats_roh: list[dict] = []
        self._chat_aktuell = None
        self._suche = ""
        self._chats: dict = {"zeilen": [], "leer": "Noch keine Chats"}
        self._seite = "chat"
        self._kopf = {"modus": "chat", "status": "", "modell": "", "modus_text": "", "art": "ok",
                      "hell": design.ist_hell(), "hell_moeglich": design.hell_moeglich(),
                      "speicher": {"an": False, "anteil": 0.0, "text": "", "farbe": "", "tipp": ""},
                      "kontext": {"an": False, "anteil": 0.0, "text": "", "farbe": "", "tipp": ""},
                      "modi": [], "modus_key": ""}
        self._modelle: dict = {"liste": [], "laedt": False}
        self._menue_punkt: QPoint | None = None
        self._gruss = {"modus": "chat", "gruss": "", "name": "NemiCLI", "buchstabe": "N", "vorschlaege": [],
                       "spruch": ""}
        self._sprueche: list[str] = []
        self._galerie = {"bilder": [], "info": ""}
        self._skills = {"liste": [], "status": ""}
        self._personas: list[dict] = []
        self._einst_roh: list[dict] = []
        self._einst_gruppen: list[dict] = []
        self._einst_seiten: list[dict] = []
        self._einst_bereiche: list[dict] = []
        self._einst_zeilen: dict[str, dict] = {}
        self._einst_aktiv = ""
        self._einst_suche = ""
        self._einst = {"status": "", "leer": True, "bereiche": [], "aktiv": "", "suche": "",
                       "kopf": {"titel": "Einstellungen", "satz": "", "ikon": "sliders"}, "abschnitte": []}

    leiste = Property("QVariant", lambda self: self._leiste, notify=leisteGeaendert)
    seite = Property(str, lambda self: self._seite, notify=seiteGeaendert)
    kopf = Property("QVariant", lambda self: self._kopf, notify=kopfGeaendert)
    gruss = Property("QVariant", lambda self: self._gruss, notify=grussGeaendert)
    galerie = Property("QVariant", lambda self: self._galerie, notify=galerieGeaendert)
    skills = Property("QVariant", lambda self: self._skills, notify=skillsGeaendert)
    personas = Property("QVariant", lambda self: self._personas, notify=personasGeaendert)
    einstellungen = Property("QVariant", lambda self: self._einst, notify=einstellungenGeaendert)
    chats = Property("QVariant", lambda self: self._chats, notify=chatsGeaendert)
    modelle = Property("QVariant", lambda self: self._modelle, notify=modelleGeaendert)

    # -- von Python ----------------------------------------------------------------------
    def leiste_setzen(self, **werte) -> None:
        self._leiste = {**self._leiste, **werte}
        self.leisteGeaendert.emit()

    def modelle_setzen(self, liste: list) -> None:
        self._modelle = {"laedt": False, "liste": [
            {"ref": str(m.get("ref") or ""), "text": str(m.get("text") or m.get("ref") or ""),
             "gruppe": str(m.get("gruppe") or ""), "aktiv": bool(m.get("aktiv"))}
            for m in liste or [] if isinstance(m, dict) and m.get("ref")]}
        self.modelleGeaendert.emit()
        punkt, self._menue_punkt = self._menue_punkt, None
        if punkt is not None:
            self.fenster.modell_menue(self._modelle["liste"], punkt)

    def chats_setzen(self, chats: list, aktuell) -> None:
        self._chats_roh = [c for c in chats or [] if isinstance(c, dict)]
        self._chat_aktuell = aktuell
        self._chats_zeigen()

    def _chats_zeigen(self) -> None:
        zeilen = chat_liste(self._chats_roh, self._chat_aktuell, self._suche)
        leer = "" if zeilen else ("Nichts gefunden" if self._suche.strip() else "Noch keine Chats")
        neu = {"zeilen": zeilen, "leer": leer}
        if neu != self._chats:
            self._chats = neu
            self.chatsGeaendert.emit()

    def seite_setzen(self, name: str) -> None:
        if name != self._seite:
            self._seite = name
            self.seiteGeaendert.emit()

    def kopf_setzen(self, **werte) -> None:
        self._kopf = {**self._kopf, **werte}
        self.kopfGeaendert.emit()

    def gruss_setzen(self, modus: str, name: str) -> None:
        neu = {"modus": modus, "gruss": GF.ChatSeite.gruss_fuer(modus, name), "name": name,
               "buchstabe": _buchstabe(name), "spruch": self._gruss.get("spruch", ""),
               "vorschlaege": [{"nr": i, "zeichen": z, "text": t, "titel": titel, "ikon": ikon}
                               for i, (z, t, titel, ikon) in enumerate(GF.VORSCHLAEGE.get(modus, []))]}
        if neu != self._gruss:                         # jeder Zustand der Sitzung ruft das – nur Änderungen zeigen
            self._gruss = neu
            self.grussGeaendert.emit()

    def sprueche_setzen(self, sprueche: list) -> None:
        """Was die Persönlichkeit selbst geschrieben hat; der gezeigte Satz bleibt, solange es ihn noch gibt."""
        self._sprueche = [s for s in sprueche or [] if isinstance(s, str) and s.strip()][:40]
        if self._gruss["spruch"] not in self._sprueche:
            self._spruch_zeigen(self._sprueche[0] if self._sprueche else "")

    def _spruch_zeigen(self, spruch: str) -> None:
        if spruch != self._gruss["spruch"]:
            self._gruss = {**self._gruss, "spruch": spruch}
            self.grussGeaendert.emit()

    def galerie_fuellen(self, bilder: list[str]) -> None:
        bilder = [b for b in bilder if isinstance(b, str) and _LOKALES_BILD.match(b)]
        self._galerie = {"bilder": [{"pfad": b, "url": QUrl.fromLocalFile(b).toString()} for b in bilder],
                         "info": (f"{len(bilder)} Bilder aus dem Ordner „Bilder“" if bilder else
                                  "Noch keine Bilder – im Chat „Male mir …“ schreiben.")}
        self.galerieGeaendert.emit()

    def skills_fuellen(self, skills: list, selbst: bool) -> None:
        self._skills = {
            "status": ("Selbst anlegen: an – ohne Prüffenster, der Skill-Wächter passt auf" if selbst
                       else "Selbst anlegen: aus – jeder Skill geht durchs Prüffenster")
            + "   ·   im Terminal: /skills selbst an|aus",
            "liste": [{"kennung": str(d.get("kennung") or ""), "name": str(d.get("name") or d.get("kennung") or ""),
                       "beschreibung": str(d.get("beschreibung") or ""), "wann": str(d.get("wann") or "–"),
                       "fuer_alle": bool(d.get("fuer_alle"))} for d in skills if isinstance(d, dict)]}
        self.skillsGeaendert.emit()

    def personas_fuellen(self, personas: list) -> None:
        self._personas = [{"key": str(d.get("key") or ""), "name": str(d.get("name") or d.get("key") or ""),
                           "kurz": str(d.get("kurz") or ""), "aktiv": bool(d.get("aktiv")),
                           "buchstabe": _buchstabe(str(d.get("name") or ""), "?"),
                           "bild": _bild_url(*_bild_daten(d.get("bild")))}
                          for d in personas if isinstance(d, dict)]
        self.personasGeaendert.emit()

    def einstell_quellen(self, gruppen, seiten) -> None:
        """Bereiche und Controllcenter-Seiten; die Anzeige erneuert einstellungen_fuellen."""
        self._einst_gruppen = list(gruppen) if isinstance(gruppen, list) else []
        self._einst_seiten = list(seiten) if isinstance(seiten, list) else []

    def einstellungen_fuellen(self, eintraege: list, gemeldet: str = "") -> None:
        self._einst_roh = [e for e in eintraege or [] if isinstance(e, dict)]
        self._einst_bereiche = einstell_bereiche(self._einst_roh, self._einst_gruppen, self._einst_seiten)
        self._einst_zeilen = {z["id"]: z for b in self._einst_bereiche for a in b["abschnitte"] for z in a["zeilen"]}
        self._einst_zeigen(gemeldet)

    def _einst_zeigen(self, status: str) -> None:
        ids = [b["id"] for b in self._einst_bereiche]
        if self._einst_aktiv not in ids:
            self._einst_aktiv = ids[0] if ids else ""
        if self._einst_suche.strip():
            abschnitte = einstell_suche(self._einst_bereiche, self._einst_suche)
            n = sum(len(a["zeilen"]) for a in abschnitte)
            kopf = {"titel": "Suche", "ikon": "search",
                    "satz": f"{n} Treffer für „{self._einst_suche.strip()}“" if n
                    else f"Nichts gefunden für „{self._einst_suche.strip()}“ – frag einfach die KI."}
        else:
            b = next((b for b in self._einst_bereiche if b["id"] == self._einst_aktiv), None)
            abschnitte = b["abschnitte"] if b else []
            kopf = ({"titel": b["titel"], "satz": b["satz"], "ikon": b["ikon"]} if b
                    else {"titel": "Einstellungen", "satz": "", "ikon": "sliders"})
        self._einst = {"status": status, "leer": not self._einst_bereiche, "aktiv": self._einst_aktiv,
                       "suche": self._einst_suche, "kopf": kopf, "abschnitte": abschnitte,
                       "bereiche": [{"id": b["id"], "titel": b["titel"], "ikon": b["ikon"]}
                                    for b in self._einst_bereiche]}
        self.einstellungenGeaendert.emit()

    # -- Klicks aus QML ------------------------------------------------------------------
    @Slot(str)
    def waehlen(self, name: str) -> None:
        if name in SEITEN:
            self.fenster.seite(name)

    @Slot()
    def neuerChat(self) -> None:  # noqa: N802 – Name in QML
        self.fenster.seite("chat", neu=True)

    @Slot(str)
    def oeffnen(self, was: str) -> None:
        if was in OEFFNEN:
            self.fenster.leitung.senden({"op": "oeffnen", "was": was})

    @Slot(float, float)
    def modellMenue(self, x: float, y: float) -> None:  # noqa: N802
        """Klick aufs Modell: Liste frisch aus der Sitzung holen, das Menü geht an dieser Stelle auf."""
        self._menue_punkt = QPoint(round(x), round(y))
        self._modelle = {**self._modelle, "laedt": True}
        self.modelleGeaendert.emit()
        self.fenster.leitung.senden({"op": "modelle"})

    @Slot(str)
    def modellWaehlen(self, ref: str) -> None:  # noqa: N802
        if any(m["ref"] == ref and not m["aktiv"] for m in self._modelle["liste"]):
            self.fenster.leitung.senden({"op": "modell", "ref": ref})

    @Slot(float, float)
    def arbeitsmodusMenue(self, x: float, y: float) -> None:  # noqa: N802
        """Klick auf den Status: Arbeitsmodus wählen wie mit Shift+Tab im Terminal."""
        self.fenster.arbeitsmodus_menue(self._kopf["modi"], self._kopf["modus_key"], QPoint(round(x), round(y)))

    @Slot()
    def hellUmschalten(self) -> None:  # noqa: N802
        if self._kopf["hell_moeglich"]:
            self.fenster.hell_umschalten()

    @Slot(str)
    def chatSuche(self, text: str) -> None:  # noqa: N802
        self._suche = str(text)[:200]
        self._chats_zeigen()

    @Slot(int)
    def chatOeffnen(self, nr: int) -> None:  # noqa: N802
        if any(z["art"] == "chat" and z["id"] == nr for z in self._chats["zeilen"]):
            self.fenster.seite("chat")
            if nr != self._chat_aktuell:
                self.fenster.leitung.senden({"op": "chat_oeffnen", "id": nr})

    @Slot()
    def profil(self) -> None:
        self.fenster.profil_oeffnen()

    @Slot(bool)
    def leisteOffen(self, auf: bool) -> None:  # noqa: N802
        self.fenster.leiste_umschalten(bool(auf))

    @Slot(str)
    def modus(self, wert: str) -> None:
        if wert in ("chat", "work") and wert != self.fenster.modus_wert:
            self.fenster.modus(wert)

    @Slot(int)
    def vorschlag(self, nr: int) -> None:
        liste = GF.VORSCHLAEGE.get(self.fenster.modus_wert, [])
        if 0 <= nr < len(liste):
            self.fenster.chat.vorschlag_nehmen(liste[nr][1])

    @Slot()
    def neuerSpruch(self) -> None:  # noqa: N802
        andere = [s for s in self._sprueche if s != self._gruss["spruch"]]
        if andere:
            self._spruch_zeigen(random.choice(andere))

    @Slot(str)
    def bild(self, pfad: str) -> None:
        if any(b["pfad"] == pfad for b in self._galerie["bilder"]):
            self.fenster.bild_gross(pfad)

    @Slot(str)
    def persona(self, key: str) -> None:
        if key and any(p["key"] == key for p in self._personas):
            self.fenster.leitung.senden({"op": "persona", "key": key})

    @Slot(str)
    def skill(self, kennung: str) -> None:
        if kennung and any(s["kennung"] == kennung for s in self._skills["liste"]):
            self.fenster.leitung.senden({"op": "skill", "kennung": kennung})

    @Slot()
    def skillNeu(self) -> None:  # noqa: N802
        self.fenster.skill_neu()

    @Slot(str)
    def einstellBereich(self, kennung: str) -> None:  # noqa: N802
        if any(b["id"] == kennung for b in self._einst_bereiche):
            self._einst_aktiv, self._einst_suche = kennung, ""
            self._einst_zeigen(self._einst["status"])

    @Slot(str)
    def einstellSuche(self, text: str) -> None:  # noqa: N802
        if text != self._einst_suche:
            self._einst_suche = text
            self._einst_zeigen(self._einst["status"])

    @Slot(str, str)
    def einstellWahl(self, kennung: str, wert: str) -> None:  # noqa: N802
        """Eine Wahl auf der Seite: nur Zeilen und Werte, die die Seite gerade zeigt."""
        z = self._einst_zeilen.get(kennung)
        if z is None:
            return
        if "befehl" in z:
            if z["art"] == "kipp" and wert in ("an", "aus"):
                wert = next((o["wert"] for o in z["optionen"] if o["text"].casefold() == wert), "")
            if not any(o["wert"] == wert for o in z["optionen"]):
                return
            self._einst_zeigen(f"⏳ {z['befehl']} {wert} …")
            self.fenster.leitung.senden({"op": "einstellung", "befehl": z["befehl"], "wert": wert})
            return
        if z["art"] == "knopf":
            self._einst_zeigen(f"⏳ {z['titel']} …")
            self.fenster.leitung.senden({"op": "kz_knopf", "id": z["seite"], "knopf": z["schluessel"]})
            return
        if z["art"] == "kipp" and wert in ("an", "aus"):
            neu = wert == "an"
        elif z["art"] == "zahl":
            neu = wert.strip().replace(",", ".") or None       # leer = Vorgabe; prüfen tut die Sitzung
        elif z["art"] == "text":
            neu = wert.strip() or None
        elif z["art"] in ("wahl", "liste") and any(o["wert"] == wert for o in z["optionen"]):
            neu = wert
        else:
            return
        self._einst_zeigen(f"⏳ {z['titel']} …")
        self.fenster.leitung.senden({"op": "kz_setzen", "id": z["seite"], "werte": {z["schluessel"]: neu}})


class QuickTeil(QWidget):
    """Ein QML-Teil des Fensters als Widget (Kontext `gui` = die Brücke)."""

    def __init__(self, datei: str, bruecke: Bruecke, parent=None, durchsichtig: bool = True):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.bruecke = bruecke
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / datei, {"gui": bruecke}, self,
                                                         durchsichtig=durchsichtig)
        lay.addWidget(self.ansicht)


class LeisteQuick(QuickTeil):
    def __init__(self, bruecke: Bruecke, parent=None):
        super().__init__(LEISTE_QML, bruecke, parent, durchsichtig=False)

    def zustand(self, z: dict) -> None:
        name = str((z.get("persona") or {}).get("name") or "NemiCLI")
        nutzer = str((z.get("profil") or {}).get("name") or "").strip() or "Du"
        self.bruecke.leiste_setzen(name=name, buchstabe=_buchstabe(name), modell=str(z.get("model") or ""),
                                   nutzer=nutzer, nutzer_buchstabe=_buchstabe(nutzer, "D"))
        self.bruecke.chats_setzen(z.get("chats") or [], z.get("chat"))


class _Seite:
    """Seite im QML-Stapel mit der Aufruf-Form der Widget-Seiten: fuellen(…)."""

    def __init__(self, fuellen):
        self.fuellen = fuellen


# ---------------------------------------------------------------------------
# Eingabe (Widgets: das Textfeld bleibt ein echtes Qt-Textfeld)
# ---------------------------------------------------------------------------

BILDER_MAX = 4                                         # Bild-Modus: so viele Bilder je Nachricht
_IKON_PFADE: dict[str, str] = {}
_IKON_CACHE: dict[tuple, QSvgRenderer] = {}


def ikon_pfade() -> dict[str, str]:
    """Pfade der Linien-Symbole aus Nemi/Ikon.qml – eine Quelle für QML und Widgets."""
    if not _IKON_PFADE:
        text = (quickbasis.qml_ordner() / "Nemi" / "Ikon.qml").read_text(encoding="utf-8")
        _IKON_PFADE.update(re.findall(r'^\s+(\w+): "(M[^"]*)"', text, re.MULTILINE))
    return _IKON_PFADE


def ikon_malen(p: QPainter, name: str, ziel: QRectF, ton: QColor, strich: float = 1.8) -> None:
    """Ein Symbol wie Nemi/Ikon.qml: 24er-Raster, runde Enden; spark und stop gefüllt."""
    pfad = ikon_pfade().get(name)
    if not pfad:
        return
    schluessel = (name, ton.name(), strich)
    if schluessel not in _IKON_CACHE:
        art = (f'fill="{ton.name()}"' if name in ("spark", "stop") else
               f'fill="none" stroke="{ton.name()}" stroke-width="{strich}" stroke-linecap="round" '
               'stroke-linejoin="round"')
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{pfad}" {art}/></svg>'
        _IKON_CACHE[schluessel] = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    p.save()
    p.setOpacity(p.opacity() * ton.alphaF())
    _IKON_CACHE[schluessel].render(p, ziel)
    p.restore()


def _mischen(a: QColor, b: QColor, anteil: float) -> QColor:
    return QColor(*(round(x + (y - x) * anteil) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


class WerkzeugKnopf(QAbstractButton):
    """Knopf der Eingabeleiste: Symbol, wahlweise mit Text; `an` = eingeschaltet (Akzentfläche)."""

    def __init__(self, ikon: str, text: str = "", tipp: str = "", parent=None, *, hoehe: int = 34,
                 toene: tuple[QColor, QColor] | None = None):
        super().__init__(parent)
        self.ikon = ikon
        self.an = False
        self.HOEHE = hoehe
        self.toene = toene                             # feste Farben (normal, darüber), z. B. auf dunklem Code
        self.setText(text)
        self.setToolTip(tipp)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        schrift = GF.schrift(9.5)
        schrift.setWeight(QFont.Weight.DemiBold)
        self.setFont(schrift)

    def sizeHint(self) -> QSize:
        if not self.text():
            return QSize(self.HOEHE, self.HOEHE)
        breite = self.fontMetrics().horizontalAdvance(self.text())
        return QSize((9 + 18 + 6 if self.ikon else 12) + breite + 12, self.HOEHE)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.updateGeometry()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rund = r.height() / 2
        ueber = self.isEnabled() and (self.underMouse() or self.isDown())
        if self.an:
            p.setPen(QPen(GF.farbe("cyan", 90), 1))
            p.setBrush(GF.farbe("cyan", 33))
            p.drawRoundedRect(r, rund, rund)
        elif ueber:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(GF.farbe("text", 15))
            p.drawRoundedRect(r, rund, rund)
        if self.toene:
            ton = self.toene[1 if ueber else 0]
        else:
            ton = GF.farbe("cyan" if self.an else "text" if ueber else "dim" if self.isEnabled() else "blass")
        g = 18 if self.HOEHE >= 32 else 15
        x = 9 if self.text() else (r.width() - g) / 2
        if self.ikon:
            ikon_malen(p, self.ikon, QRectF(x, (r.height() - g) / 2 + 0.5, g, g), ton)
        if self.text():
            p.setPen(ton)
            p.setFont(self.font())
            links = x + g + 6 if self.ikon else 12
            p.drawText(QRectF(links, 0, r.width() - links, r.height()),
                       int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self.text())


class SendeKnopf(QAbstractButton):
    """Runder Senden-Knopf im Glut-Verlauf mit Schein; leer gedämpft, während einer Antwort ein Stopp-Knopf."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bereit = False
        self.stopp = False
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def zustand(self, *, bereit: bool | None = None, stopp: bool | None = None) -> None:
        self.bereit = self.bereit if bereit is None else bereit
        self.stopp = self.stopp if stopp is None else stopp
        self.setToolTip("Stopp (Esc)" if self.stopp else "Senden (Enter)")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(3, 2, 38, 38)
        if self.underMouse() and self.isEnabled() and (self.bereit or self.stopp):
            r.adjust(-0.8, -1.6, 0.8, 0)
        aktiv = self.isEnabled() and self.bereit and not self.stopp
        if aktiv:                                      # Schein unter dem Knopf
            schein = QRadialGradient(QPointF(r.center().x(), r.center().y() + 4), 24)
            schein.setColorAt(0.55, GF.farbe("cyan", 90))
            schein.setColorAt(1.0, GF.farbe("cyan", 0))
            p.fillRect(self.rect(), schein)
        p.setPen(Qt.PenStyle.NoPen)
        if self.stopp and self.isEnabled():
            p.setBrush(GF.farbe("text"))
            ton = GF.farbe("grund")
        elif aktiv:
            p.setBrush(GF.verlauf_farbe(r))
            ton = QColor("#ffffff")
        else:
            p.setBrush(GF.farbe("flaeche_hoch"))
            ton = GF.farbe("blass")
        p.drawEllipse(r)
        ikon_malen(p, "stop" if self.stopp else "arrowUp", QRectF(r.center().x() - 9, r.center().y() - 9, 18, 18),
                   ton, 2.2)


class Trennlinie(QWidget):
    """Feine Linie zwischen Textfeld und Werkzeugleiste der Eingabe."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(5)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setPen(QPen(GF.farbe("flaeche_hoch"), 1))
        p.drawLine(QPointF(0, 2.5), QPointF(self.width() - 8, 2.5))


class EingabeQuick(GF.Eingabe):
    """Eingabe: Karte mit Anhängen und Textfeld, darunter Anhängen, Bild-Modus mit Anzahl, Denkstufe,
    Tastenhinweis und runder Senden-Knopf (während einer Antwort: Stopp). Dateien legt man über dem Chat ab."""
    stopp = Signal()
    denken_waehlen = Signal(str)

    RAND = 14                                          # Platz für Schatten und Fokusring
    RUND = 24

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.anhaenge: list[str] = []
        self.bild_an = False
        self.bild_anzahl = 1
        self.arbeitet = False
        self.fokus = False
        self.staerke = ""
        self.staerken: list[dict] = []
        self._menue: QMenu | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(self.RAND, self.RAND - 6, self.RAND, self.RAND + 2)
        self.pille = QWidget()
        innen = QVBoxLayout(self.pille)
        innen.setContentsMargins(18, 10, 10, 8)
        innen.setSpacing(4)
        self.chips_w = QWidget()
        self.chips = QHBoxLayout(self.chips_w)
        self.chips.setContentsMargins(0, 0, 0, 4)
        self.chips.addStretch(1)
        self.chips_w.hide()
        innen.addWidget(self.chips_w)
        self.feld = GF.Textfeld()
        self.feld.setAcceptDrops(False)                # Dateien nimmt die Ablage über dem Chat
        self.feld.abschicken.connect(self._abschicken)
        self.feld.installEventFilter(self)
        self.feld.textChanged.connect(self._knopf_zustand)
        self.feld.hoehe_neu.connect(self._hoehe_anpassen)
        innen.addWidget(self.feld)
        innen.addWidget(Trennlinie())

        leiste = QHBoxLayout()
        leiste.setContentsMargins(0, 0, 0, 0)
        leiste.setSpacing(6)
        self.plus = WerkzeugKnopf("clip", tipp="Datei oder Bild anhängen")
        self.plus.clicked.connect(self._waehlen)
        self.dateien = self.plus
        self.bild = WerkzeugKnopf("image", "Bild", "Bild-Modus: die KI malt zu deiner Nachricht")
        self.bild.clicked.connect(lambda: self.bild_setzen(not self.bild_an))
        self.anzahl = WerkzeugKnopf("", "×1", "Wie viele Bilder?")
        self.anzahl.clicked.connect(self._anzahl_menue)
        self.anzahl.hide()
        self.denken = WerkzeugKnopf("brain", "", "Denkstufe")
        self.denken.clicked.connect(self._denken_menue)
        self.denken.hide()
        self.ordner = WerkzeugKnopf("archive", "", "Arbeitsordner")
        self.ordner.setEnabled(False)
        self.extra_w = self.ordner
        self.tasten = GF.label("Enter senden · Shift+Enter neue Zeile", 9, "blass", umbruch=False)
        self.knopf = SendeKnopf()
        self.knopf.clicked.connect(self._knopf_klick)
        for w in (self.plus, self.bild, self.anzahl, self.denken, self.ordner):
            leiste.addWidget(w)
        leiste.addSpacing(6)
        leiste.addWidget(self.tasten, 1)
        leiste.addWidget(self.knopf)
        innen.addLayout(leiste)
        v.addWidget(self.pille)
        self.modus("chat")
        self._knopf_zustand()
        self._hoehe_anpassen()

    def _hoehe_anpassen(self) -> None:
        """Eingabe sofort auf die Höhe ihres Inhalts setzen: Sie wächst nach oben, die Leiste rutscht mit
        und liegt nie über dem Text. Über die Layout-Anfrage allein hinkt sie eine Zeile hinterher; gemessen
        wird nach dem laufenden Ereignis, wenn die Größen der Kinder feststehen."""
        GF.QTimer.singleShot(0, self, self._hoehe_setzen)    # mit self: entfällt, wenn die Eingabe schon weg ist

    def _hoehe_setzen(self) -> None:
        for lay in (self.pille.layout(), self.layout()):
            lay.invalidate()
        self.setFixedHeight(self.layout().sizeHint().height())

    # -- Zustand -------------------------------------------------------------------------
    def eventFilter(self, obj, e):
        if obj is self.feld and e.type() in (e.Type.FocusIn, e.Type.FocusOut):
            self.fokus = e.type() == e.Type.FocusIn
            self.update()
        return False

    def modus(self, wert: str, ordner: str = "", name: str = "NemiCLI") -> None:
        self.feld.setPlaceholderText(f"Mit {name} arbeiten …" if wert == "work" else f"Frag {name} …")
        self.ordner.setVisible(wert == "work")
        if ordner:
            self.ordner.setText(GF.Path(ordner).name or ordner)
            self.ordner.setToolTip(f"Arbeitsordner: {ordner}")

    def beschaeftigt(self, an: bool) -> None:
        self.arbeitet = an
        self._knopf_zustand()

    def _knopf_zustand(self) -> None:
        self.knopf.zustand(bereit=bool(self.feld.toPlainText().strip() or self.anhaenge), stopp=self.arbeitet)

    def bild_setzen(self, an: bool) -> None:
        self.bild_an = an
        self.bild.an = an
        self.anzahl.setVisible(an)
        self.bild.update()
        self.update()

    def anzahl_setzen(self, n: int) -> None:
        self.bild_anzahl = max(1, min(BILDER_MAX, int(n)))
        self.anzahl.setText(f"×{self.bild_anzahl}")

    def denken_setzen(self, staerke: str, staerken: list) -> None:
        self.staerken = [s for s in staerken or [] if isinstance(s, dict) and s.get("wert")]
        self.staerke = str(staerke or "")
        self.denken.setText(self.staerke)
        self.denken.setVisible(bool(self.staerken and self.staerke))

    # -- Menüs ---------------------------------------------------------------------------
    def _menue_zeigen(self, menue: QMenu, knopf: QWidget) -> None:
        menue.setStyleSheet(menue_stil())
        hoehe = menue.sizeHint().height()
        menue.popup(knopf.mapToGlobal(QPoint(0, -hoehe - 6)))
        self._menue = menue

    def _anzahl_menue(self) -> None:
        menue = QMenu(self)
        for n in range(1, BILDER_MAX + 1):
            haken = "✓   " if n == self.bild_anzahl else "     "
            eintrag = menue.addAction(haken + f"{n} {'Bild' if n == 1 else 'Bilder'}")
            eintrag.triggered.connect(lambda _=False, n=n: self.anzahl_setzen(n))
        self._menue_zeigen(menue, self.anzahl)

    def _denken_menue(self) -> None:
        menue = QMenu(self)
        menue.addAction("DENKSTUFE").setEnabled(False)
        for s in self.staerken:
            text = " ".join(str(s.get("text") or "").split())
            text = text if len(text) <= 70 else text[:69] + "…"
            eintrag = menue.addAction(("✓   " if s["wert"] == self.staerke else "     ") + s["wert"]
                                      + (f"  –  {text}" if text else ""))
            eintrag.triggered.connect(lambda _=False, w=s["wert"]: self.denken_waehlen.emit(w))
        self._menue_zeigen(menue, self.denken)

    # -- Senden, Stopp, Anhänge ------------------------------------------------------------
    def _knopf_klick(self) -> None:
        if self.arbeitet:
            self.stopp.emit()
        else:
            self._abschicken()

    def _abschicken(self):
        if self.arbeitet:
            return
        super()._abschicken()
        self._chips_zeigen()

    def entwurf(self) -> dict:
        return {**super().entwurf(), "bild_an": self.bild_an, "bild_anzahl": self.bild_anzahl}

    def entwurf_setzen(self, e: dict) -> None:
        super().entwurf_setzen(e)
        self.anzahl_setzen(e["bild_anzahl"])
        self.bild_setzen(e["bild_an"])

    def _anhaengen(self, pfad: str) -> None:
        super()._anhaengen(pfad)
        self._chips_zeigen()

    def _entfernen(self, chip, pfad):
        super()._entfernen(chip, pfad)
        self._chips_zeigen()

    def _chips_zeigen(self) -> None:
        self.chips_w.setVisible(bool(self.anhaenge))
        self._knopf_zustand()
        self._hoehe_anpassen()

    # -- Aussehen ------------------------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.tasten.setVisible(self.width() > 640)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.pille.geometry()).adjusted(0.5, 0.5, -0.5, -0.5)
        hell = design.ist_hell()
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(1, 9):                          # weicher Schatten nach unten
            p.setBrush(QColor(0, 0, 0, (5 if hell else 14) - i // 2))
            p.drawRoundedRect(r.adjusted(-i * 0.8, i * 0.6, i * 0.8, i * 1.2), self.RUND + i, self.RUND + i)
        leuchten = self.fokus or self.bild_an
        if leuchten:                                   # Fokusring: 4 px Akzent, durchscheinend
            p.setBrush(GF.farbe("cyan", 34))
            p.drawRoundedRect(r.adjusted(-4, -4, 4, 4), self.RUND + 4, self.RUND + 4)
        rand = _mischen(GF.farbe("flaeche_hoch"), GF.farbe("cyan"), 0.6) if leuchten else GF.farbe("flaeche_hoch")
        p.setPen(QPen(rand, 1))
        p.setBrush(GF.farbe("flaeche"))
        p.drawRoundedRect(r, self.RUND, self.RUND)


class AblageHinweis(QWidget):
    """Über dem Chat, solange Dateien darüber gezogen werden: gestrichelter Rahmen, Büroklammer, „Datei hier
    ablegen“. Nimmt die Ablage selbst an und meldet die lokalen Pfade."""
    abgelegt = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.hide()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragLeaveEvent(self, _):
        self.hide()

    def dropEvent(self, e):
        self.hide()
        pfade = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if pfade:
            e.acceptProposedAction()
            self.abgelegt.emit(pfade)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        stift = QPen(GF.farbe("cyan"), 2, Qt.PenStyle.DashLine)
        p.setPen(stift)
        p.setBrush(GF.farbe("grund", 217))
        p.drawRoundedRect(r, 20, 20)
        m = r.center()
        ikon_malen(p, "clip", QRectF(m.x() - 20, m.y() - 34, 40, 40), GF.farbe("cyan"))
        schrift = GF.schrift(11)
        schrift.setWeight(QFont.Weight.DemiBold)
        p.setFont(schrift)
        p.setPen(GF.farbe("cyan"))
        p.drawText(QRectF(r.left(), m.y() + 14, r.width(), 30), int(Qt.AlignmentFlag.AlignHCenter),
                   "Datei hier ablegen")


# ---------------------------------------------------------------------------
# Antworten: Avatar und Meta, Glut-Blase, dunkle Codeblöcke, Zitate mit Akzentbalken
# ---------------------------------------------------------------------------

# Codeblöcke bleiben in Hell und Dunkel dunkel
CODE = {"grund": "#0c0b10", "kopf": "#16141c", "text": "#e8e4ef", "leise": "#9d96aa", "hell": "#ffffff",
        "k": "#ff8fa3", "s": "#ffd28a", "n": "#8fd0ff", "c": "#6f6880", "f": "#b9a6ff"}
_ZAUN = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)[^`]*$")


def abschnitte(text: str) -> list[tuple[str, str, str]]:
    """Antworttext in („text“, "", Markdown) und („code“, Sprache, Code) zerlegen. Ein offener Zaun (die Antwort
    läuft noch) gilt bis zum Ende als Code."""
    teile: list[tuple[str, str, str]] = []
    zeilen = text.split("\n")
    puffer: list[str] = []
    i = 0
    while i < len(zeilen):
        m = _ZAUN.match(zeilen[i])
        if not m:
            puffer.append(zeilen[i])
            i += 1
            continue
        zaun = m.group(1)
        schluss = re.compile(rf"^ {{0,3}}{re.escape(zaun[0])}{{{len(zaun)},}}\s*$")
        ende = i + 1
        while ende < len(zeilen) and not schluss.match(zeilen[ende]):
            ende += 1
        if "\n".join(puffer).strip():
            teile.append(("text", "", "\n".join(puffer)))
        puffer = []
        teile.append(("code", m.group(2).lower(), "\n".join(zeilen[i + 1:ende])))
        i = ende + 1
    if "\n".join(puffer).strip():
        teile.append(("text", "", "\n".join(puffer)))
    return teile


def code_html(sprache: str, code: str) -> str:
    """Code als HTML mit Syntaxfarben; jedes Zeichen kommt maskiert aus dem Code, nichts anderes."""
    from pygments.lexers import get_lexer_by_name
    from pygments.lexers.special import TextLexer
    from pygments.token import Comment, Keyword, Name, Number, String
    try:
        lexer = get_lexer_by_name(sprache) if sprache else TextLexer()
    except Exception:
        lexer = TextLexer()
    arten = ((Comment, "c"), (Keyword, "k"), (String, "s"), (Number, "n"), (Name.Function, "f"), (Name.Class, "f"),
             (Name.Builtin, "f"), (Name.Decorator, "f"))
    teile = []
    for art, wert in lexer.get_tokens(code):
        stueck = html.escape(wert)
        farbe = next((CODE[k] for oben, k in arten if art in oben), None)
        if farbe:
            kursiv = "font-style:italic;" if art in Comment else ""
            stueck = f'<span style="color:{farbe};{kursiv}">{stueck}</span>'
        teile.append(stueck)
    return f'<pre style="margin:0;color:{CODE["text"]};">{"".join(teile).rstrip()}</pre>'


class _CodeFeld(QTextBrowser):
    def loadResource(self, typ, name):                 # nie etwas nachladen
        return None


class CodeKasten(QWidget):
    """Codeblock: Kopfzeile mit Sprache und Kopieren, darunter der Code (einfärbt, ohne Umbruch, waagerecht
    rollbar)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sprache = ""
        self.code: str | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(1, 1, 1, 1)
        v.setSpacing(0)
        kopf = QHBoxLayout()
        kopf.setContentsMargins(14, 3, 6, 3)
        self.name = QLabel()
        self.name.setFont(QFont("Consolas", 9))
        self.name.setStyleSheet(f"color: {CODE['leise']}; background: transparent;")
        self.kopieren = WerkzeugKnopf("copy", "Kopieren", "Code kopieren", hoehe=28,
                                      toene=(QColor("#b8b1c4"), QColor(CODE["hell"])))
        self.kopieren.clicked.connect(self._kopieren)
        kopf.addWidget(self.name)
        kopf.addStretch(1)
        kopf.addWidget(self.kopieren)
        v.addLayout(kopf)
        self.feld = _CodeFeld()
        self.feld.setFrameShape(QFrame.Shape.NoFrame)
        self.feld.setOpenLinks(False)
        self.feld.setLineWrapMode(QTextBrowser.LineWrapMode.NoWrap)
        self.feld.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.feld.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        leiste = GF.DuenneLeiste()
        leiste.setOrientation(Qt.Orientation.Horizontal)
        leiste.setMinimumWidth(0)
        leiste.setMaximumWidth(16777215)
        leiste.setFixedHeight(10)
        self.feld.setHorizontalScrollBar(leiste)
        self.feld.setFont(QFont("Consolas", 10))
        self.feld.setStyleSheet("QTextBrowser { background: transparent; }")
        self.feld.viewport().setAutoFillBackground(False)
        self.feld.document().setDocumentMargin(14)
        self.feld.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        v.addWidget(self.feld)

    def setzen(self, sprache: str, code: str) -> None:
        if (sprache, code) == (self.sprache, self.code):
            return
        self.sprache, self.code = sprache, code
        self.name.setText(sprache or "code")
        self.feld.setHtml(code_html(sprache, code))
        self._hoehe()

    def _hoehe(self) -> None:
        extra = 10 if self.feld.document().idealWidth() > self.feld.viewport().width() else 0
        self.feld.setFixedHeight(int(self.feld.document().size().height()) + extra)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._hoehe()

    def _kopieren(self) -> None:
        QApplication.clipboard().setText(self.code or "")
        self.kopieren.ikon = "check"
        self.kopieren.setText("Kopiert")
        GF.QTimer.singleShot(1500, self._kopiert_zurueck)

    def _kopiert_zurueck(self) -> None:
        self.kopieren.ikon = "copy"
        self.kopieren.setText("Kopieren")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        form = QPainterPath()
        form.addRoundedRect(r, 14, 14)
        p.fillPath(form, QColor(CODE["grund"]))
        p.save()
        p.setClipPath(form)
        kopf = self.feld.geometry().top()
        p.fillRect(QRectF(r.left(), r.top(), r.width(), kopf - r.top()), QColor(CODE["kopf"]))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawPath(form)


class MarkdownQuick(GF.Markdown):
    """Markdown wie gui_fenster; Zitate bekommen einen Akzentbalken links auf leichter Glut-Fläche."""

    def setzen(self, text: str) -> None:
        super().setzen(text)
        doc = self.document()
        cursor = GF.QTextCursor(doc)
        cursor.beginEditBlock()
        blk = doc.begin()
        while blk.isValid():
            if blk.blockFormat().hasProperty(QTextFormat.Property.BlockQuoteLevel):
                fmt = GF.QTextBlockFormat(blk.blockFormat())
                fmt.clearBackground()
                fmt.setLeftMargin(16)
                fmt.setRightMargin(8)
                cursor.setPosition(blk.position())
                cursor.setBlockFormat(fmt)
                zeichen = QTextCharFormat()
                zeichen.setFontItalic(False)
                cursor.setPosition(blk.position() + blk.length() - 1, GF.QTextCursor.MoveMode.KeepAnchor)
                cursor.mergeCharFormat(zeichen)
            blk = blk.next()
        cursor.endEditBlock()

    def zitat_flaechen(self) -> list[QRectF]:
        """Flächen der Zitate (zusammenhängende Zitat-Blöcke als eine) im Dokument."""
        flaechen: list[QRectF] = []
        layout = self.document().documentLayout()
        vorher = False
        blk = self.document().begin()
        while blk.isValid():
            zitat = blk.blockFormat().hasProperty(QTextFormat.Property.BlockQuoteLevel)
            if zitat:
                r = layout.blockBoundingRect(blk)
                if vorher:
                    flaechen[-1] = flaechen[-1].united(r)
                else:
                    flaechen.append(QRectF(r))
            vorher = zitat
            blk = blk.next()
        return [QRectF(0, f.top() - 2, self.viewport().width(), f.height() + 2) for f in flaechen]

    def paintEvent(self, e):
        flaechen = self.zitat_flaechen()
        if flaechen:
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for r in flaechen:
                form = QPainterPath()
                form.addRoundedRect(r, 10, 10)
                ecke = QPainterPath()
                ecke.addRect(QRectF(r.left(), r.top(), 12, r.height()))
                p.fillPath(form.united(ecke), GF.farbe("cyan", 26))
                p.fillRect(QRectF(r.left(), r.top(), 3, r.height()), GF.farbe("cyan"))
            p.end()
        super().paintEvent(e)


# ---------------------------------------------------------------------------
# Karten im Chat (OpenStreetMap): Markierung [[karte: Ort | ZOOM]] in der Antwort
# ---------------------------------------------------------------------------

class KartenDienst(QObject):
    """Ortssuche und Kacheln für die Karten im Chat: fragt die Sitzung, merkt sich die Antworten."""
    ort_da = Signal(str)                                  # Suchschlüssel (casefold)
    kacheln_da = Signal()
    BILDER_MAX = 400                                       # so viele Kacheln bleiben als Bild im Speicher
    NEU_FRAGEN_S = 30.0                                    # unbeantwortete Kacheln danach noch einmal anfordern

    def __init__(self, senden, parent=None):
        super().__init__(parent)
        self._senden = senden
        self.orte: dict[str, dict] = {}
        self._suche_offen: set[str] = set()
        self.dateien: dict[tuple, str] = {}
        self._offen: dict[tuple, float] = {}
        self._bilder: dict[str, QPixmap] = {}

    def ort(self, frage: str, neu: bool = False) -> dict | None:
        """{treffer, fehler} oder None, solange die Sitzung sucht."""
        k = frage.casefold()
        if neu:
            self.orte.pop(k, None)
            self._suche_offen.discard(k)
        if k in self.orte:
            return self.orte[k]
        if k not in self._suche_offen:
            self._suche_offen.add(k)
            self._senden({"op": "karte_suche", "frage": frage})
        return None

    def ort_gekommen(self, ev: dict) -> None:
        k = str(ev.get("frage") or "").casefold()
        t = ev.get("treffer")
        gueltig = (isinstance(t, dict) and all(isinstance(t.get(f), (int, float)) and not isinstance(t.get(f), bool)
                                               for f in ("lat", "lon", "zoom"))
                   and -90 <= t["lat"] <= 90 and -180 <= t["lon"] <= 180)
        self._suche_offen.discard(k)
        self.orte[k] = {"treffer": {"name": str(t.get("name") or "")[:300], "lat": float(t["lat"]),
                                    "lon": float(t["lon"]), "zoom": int(t["zoom"])} if gueltig else None,
                        "fehler": "" if gueltig else str(ev.get("fehler") or "Ort nicht gefunden")[:200]}
        self.ort_da.emit(k)

    def anfordern(self, z: int, liste: list) -> None:
        jetzt = time.monotonic()
        fehlt = [[x, y] for x, y in liste if (z, x, y) not in self.dateien
                 and jetzt - self._offen.get((z, x, y), -1e9) > self.NEU_FRAGEN_S][:karte.KACHELN_JE_AUFTRAG]
        if fehlt:
            self._offen.update({(z, x, y): jetzt for x, y in fehlt})
            self._senden({"op": "kacheln", "z": z, "liste": fehlt})

    def kacheln_gekommen(self, ev: dict) -> None:
        z = ev.get("z")
        for d in ev.get("dateien") or []:
            if (isinstance(d, list) and len(d) == 3 and karte.kachel_gueltig(z, d[0], d[1])
                    and isinstance(d[2], str) and d[2].lower().endswith(".png")):
                self.dateien[(z, d[0], d[1])] = d[2]
                self._offen.pop((z, d[0], d[1]), None)
        self.kacheln_da.emit()

    def kachel(self, z: int, x: int, y: int) -> QPixmap | None:
        pfad = self.dateien.get((z, x, y))
        if pfad is None:
            return None
        if pfad not in self._bilder:
            if len(self._bilder) >= self.BILDER_MAX:
                self._bilder.pop(next(iter(self._bilder)))
            bild = QPixmap(pfad)
            if bild.isNull():
                self.dateien.pop((z, x, y), None)
                return None
            self._bilder[pfad] = bild
        return self._bilder[pfad]


_NADEL = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 32"><path fill="{f}" stroke="#ffffff" '
          'stroke-width="1.4" d="M12 1C6 1 1 5.8 1 11.9 1 20.4 12 31 12 31s11-10.6 11-19.1C23 5.8 18 1 12 1z"/>'
          '<circle cx="12" cy="12" r="4.4" fill="#ffffff"/></svg>')


class _KartenKnopf(QAbstractButton):
    """Kleiner Knopf auf der Karte: +, − oder Zurück zum Ort."""

    def __init__(self, zeichen: str, tipp: str, parent=None):
        super().__init__(parent)
        self.zeichen = zeichen
        self.setToolTip(tipp)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(GF.farbe("rand"), 1))
        p.setBrush(GF.farbe("flaeche_hoch" if self.underMouse() else "flaeche", 235))
        p.drawRoundedRect(r, 8, 8)
        if self.zeichen == "heim":
            ikon_malen(p, "compass", QRectF(r.center().x() - 8, r.center().y() - 8, 16, 16), GF.farbe("text"))
            return
        p.setPen(QPen(GF.farbe("text"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        c = r.center()
        p.drawLine(QPointF(c.x() - 6, c.y()), QPointF(c.x() + 6, c.y()))
        if self.zeichen == "+":
            p.drawLine(QPointF(c.x(), c.y() - 6), QPointF(c.x(), c.y() + 6))


class KartenKasten(QWidget):
    """Karte im Chat: Kacheln aus OpenStreetMap, Nadel am Ort, Ziehen verschiebt, +/− und Doppelklick
    zoomen, das Mausrad erst nach einem Klick in die Karte (sonst rollt der Chat). Darunter Ort und Link."""

    KARTE = 300                                            # Höhe der Kartenfläche
    LEISTE = 42
    WARTEN = 58

    def __init__(self, frage: str, zoom_wunsch: int | None, dienst: KartenDienst | None, parent=None):
        super().__init__(parent)
        self.frage, self.zoom_wunsch, self.dienst = frage, zoom_wunsch, dienst
        self.treffer: dict | None = None
        self.fehler = ""
        self.z, self.cx, self.cy = 14, 0.0, 0.0
        self._zug: tuple | None = None
        self._links: dict[str, QRectF] = {}
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.knoepfe = [_KartenKnopf("+", "Hineinzoomen", self), _KartenKnopf("−", "Herauszoomen", self),
                        _KartenKnopf("heim", "Zurück zum Ort", self)]
        self.knoepfe[0].clicked.connect(lambda: self.zoomen(1))
        self.knoepfe[1].clicked.connect(lambda: self.zoomen(-1))
        self.knoepfe[2].clicked.connect(self.heim)
        self.nochmal = WerkzeugKnopf("refresh", "Nochmal", "Ort noch einmal suchen", self, hoehe=30)
        self.nochmal.clicked.connect(lambda: self._suchen(neu=True))
        self._anfrage = GF.QTimer(self)                    # Kacheln anfordern, wenn die Ansicht kurz ruht
        self._anfrage.setSingleShot(True)
        self._anfrage.setInterval(120)
        self._anfrage.timeout.connect(self._kacheln_anfordern)
        if dienst is not None:
            dienst.ort_da.connect(self._ort_da)
            dienst.kacheln_da.connect(self.update)
        self._suchen()

    # -- Zustand ---------------------------------------------------------------------------
    def _suchen(self, neu: bool = False) -> None:
        self.treffer, self.fehler = None, ""
        stand = self.dienst.ort(self.frage, neu) if self.dienst is not None else None
        if stand is not None:
            self._ort_setzen(stand)
        self._form()

    def _ort_da(self, schluessel: str) -> None:
        if schluessel == self.frage.casefold() and self.dienst is not None and self.treffer is None:
            stand = self.dienst.orte.get(schluessel)
            if stand is not None:
                self._ort_setzen(stand)
                self._form()

    def _ort_setzen(self, stand: dict) -> None:
        self.treffer, self.fehler = stand.get("treffer"), str(stand.get("fehler") or "")
        if self.treffer:
            self.heim()

    def heim(self) -> None:
        if not self.treffer:
            return
        self.z = self.zoom_wunsch or self.treffer["zoom"]
        self.cx, self.cy = karte.zu_pixel(self.treffer["lat"], self.treffer["lon"], self.z)
        self._geaendert()

    def _geaendert(self) -> None:
        self._anfrage.start()
        self.update()

    def sichtbar(self) -> list[tuple[int, int, QRectF]]:
        """(x, y, Zielfläche) der Kacheln, die die Kartenfläche gerade braucht."""
        w, h, n, k = float(self.width()), float(self.KARTE), 2 ** self.z, karte.KACHEL
        ox, oy = round(w / 2 - self.cx), round(h / 2 - self.cy)       # ganze Pixel: keine Nähte zwischen Kacheln
        aus = []
        for ty in range(math.floor((self.cy - h / 2) / k), math.floor((self.cy + h / 2) / k) + 1):
            if 0 <= ty < n:
                for tx in range(math.floor((self.cx - w / 2) / k), math.floor((self.cx + w / 2) / k) + 1):
                    aus.append((tx % n, ty, QRectF(tx * k + ox, ty * k + oy, k, k)))
        return aus

    def _kacheln_anfordern(self) -> None:
        if self.treffer and self.dienst is not None:
            self.dienst.anfordern(self.z, [[x, y] for x, y, _ in self.sichtbar()
                                           if self.dienst.kachel(self.z, x, y) is None])

    def _form(self) -> None:
        self.setFixedHeight(self.KARTE + self.LEISTE if self.treffer else self.WARTEN)
        for k in self.knoepfe:
            k.setVisible(bool(self.treffer))
        self.nochmal.setVisible(bool(self.fehler) and not self.treffer)
        self._knoepfe_setzen()
        self.update()

    def _knoepfe_setzen(self) -> None:
        for i, k in enumerate(self.knoepfe):
            k.move(self.width() - 40, 10 + i * 36)
        self.nochmal.adjustSize()
        self.nochmal.move(self.width() - self.nochmal.sizeHint().width() - 14, (self.WARTEN - 30) // 2)
        self.nochmal.resize(self.nochmal.sizeHint())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._knoepfe_setzen()
        if self.treffer:
            self._anfrage.start()

    # -- Bedienung -------------------------------------------------------------------------
    def zoomen(self, dz: int, punkt: QPointF | None = None) -> None:
        z = max(karte.MIN_ZOOM, min(karte.MAX_ZOOM, self.z + dz))
        if not self.treffer or z == self.z:
            return
        mx, my = ((punkt.x() - self.width() / 2, punkt.y() - self.KARTE / 2) if punkt is not None else (0.0, 0.0))
        f = 2 ** (z - self.z)
        self.cx, self.cy, self.z = (self.cx + mx) * f - mx, (self.cy + my) * f - my, z
        self._geaendert()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self.treffer and ev.position().y() < self.KARTE:
            self._zug = (ev.position(), self.cx, self.cy, False)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._zug is not None:
            start, cx, cy, _ = self._zug
            d = ev.position() - start
            self.cx = cx - d.x()
            self.cy = max(0.0, min(karte.welt(self.z), cy - d.y()))
            self._zug = (start, cx, cy, True)
            self._geaendert()
        else:
            ueber = any(r.contains(ev.position()) for r in self._links.values())
            self.setCursor(Qt.CursorShape.PointingHandCursor if ueber else
                           Qt.CursorShape.OpenHandCursor if self.treffer and ev.position().y() < self.KARTE
                           else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        gezogen = self._zug is not None and self._zug[3]
        self._zug = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if not gezogen and ev.button() == Qt.MouseButton.LeftButton:
            for name, r in self._links.items():
                if r.contains(ev.position()):
                    QDesktopServices.openUrl(QUrl(self._link(name)))
        super().mouseReleaseEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        if ev.position().y() < self.KARTE:
            self.zoomen(1, ev.position())

    def wheelEvent(self, ev):
        if not self.hasFocus() or not self.treffer or ev.angleDelta().y() == 0:
            ev.ignore()                                    # der Chat rollt weiter
            return
        self.zoomen(1 if ev.angleDelta().y() > 0 else -1, ev.position())
        ev.accept()

    def _link(self, name: str) -> str:
        if name == "quelle":
            return karte.QUELLE_URL
        return karte.osm_link(self.treffer["lat"], self.treffer["lon"], self.z)

    # -- Zeichnen --------------------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rahmen = QPainterPath()
        rahmen.addRoundedRect(r, 14, 14)
        p.fillPath(rahmen, GF.farbe("flaeche"))
        self._links = {}
        if not self.treffer:
            self._warten_malen(p, r)
        else:
            self._karte_malen(p, r, rahmen)
        p.setClipping(False)
        p.setPen(QPen(GF.farbe("rand"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(rahmen)

    def _warten_malen(self, p: QPainter, r: QRectF) -> None:
        ton = GF.farbe("fehler" if self.fehler else "blass")
        ikon_malen(p, "search", QRectF(r.left() + 16, r.center().y() - 9, 18, 18), ton)
        p.setFont(GF.schrift(9.5))
        p.setPen(ton if self.fehler else GF.farbe("dim"))
        text = f"Karte: {self.fehler}" if self.fehler else f"Suche „{self.frage}“ auf der Karte …"
        rechts = self.nochmal.width() + 30 if self.nochmal.isVisible() else 16
        feld = QRectF(r.left() + 44, r.top(), r.width() - 44 - rechts, r.height())
        p.drawText(feld, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(feld.width())))

    def _karte_malen(self, p: QPainter, r: QRectF, rahmen: QPainterPath) -> None:
        flaeche = QRectF(r.left(), r.top(), r.width(), self.KARTE)
        p.save()
        p.setClipPath(rahmen)
        p.setClipRect(flaeche, Qt.ClipOperation.IntersectClip)
        p.fillRect(flaeche, GF.farbe("flaeche_hell"))
        w, h = flaeche.width(), flaeche.height()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for x, y, ziel in self.sichtbar():
            bild = self.dienst.kachel(self.z, x, y) if self.dienst is not None else None
            if bild is not None:
                p.drawPixmap(ziel.translated(flaeche.left(), flaeche.top()), bild, QRectF(bild.rect()))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        px, py = karte.zu_pixel(self.treffer["lat"], self.treffer["lon"], self.z)
        nx, ny = flaeche.left() + px + round(w / 2 - self.cx), flaeche.top() + py + round(h / 2 - self.cy)
        _svg_malen(p, _NADEL.format(f=GF.farbe("cyan").name()), QRectF(nx - 12, ny - 32, 24, 32))
        p.setFont(GF.schrift(7.5))                         # Quellenangabe (OSM-Lizenz), klickbar
        text = karte.QUELLE
        tb = p.fontMetrics().horizontalAdvance(text) + 12
        quelle = QRectF(flaeche.right() - tb - 1, flaeche.bottom() - 18, tb, 18)
        p.fillRect(quelle, GF.farbe("flaeche", 210))
        p.setPen(GF.farbe("dim"))
        p.drawText(quelle, int(Qt.AlignmentFlag.AlignCenter), text)
        self._links["quelle"] = quelle
        p.restore()
        p.setPen(QPen(GF.farbe("rand"), 1))
        p.drawLine(QPointF(r.left(), flaeche.bottom()), QPointF(r.right(), flaeche.bottom()))
        leiste = QRectF(r.left() + 14, flaeche.bottom(), r.width() - 28, self.LEISTE)
        p.setFont(GF.schrift(9.5))
        link = "In OpenStreetMap öffnen ↗"
        lb = p.fontMetrics().horizontalAdvance(link)
        p.setPen(GF.farbe("cyan"))
        osm = QRectF(leiste.right() - lb, leiste.top(), lb, leiste.height())
        p.drawText(osm, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight), link)
        self._links["osm"] = osm
        ikon_malen(p, "pin", QRectF(leiste.left(), leiste.center().y() - 8, 16, 16), GF.farbe("cyan"))
        p.setPen(GF.farbe("text"))
        name = QRectF(leiste.left() + 24, leiste.top(), leiste.width() - lb - 40, leiste.height())
        p.drawText(name, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   p.fontMetrics().elidedText(self.treffer["name"], Qt.TextElideMode.ElideRight, int(name.width())))


_SVG_CACHE: dict[str, QSvgRenderer] = {}


def _svg_malen(p: QPainter, svg: str, ziel: QRectF) -> None:
    if svg not in _SVG_CACHE:
        _SVG_CACHE[svg] = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    _SVG_CACHE[svg].render(p, ziel)


class AntwortFlaeche(QWidget):
    """Antworttext in Abschnitten untereinander: Markdown und Codeblöcke, eine Karten-Markierung wird zur Karte am
    Ende. Beim Streamen werden die vorhandenen Abschnitte weiterverwendet, nur Geändertes wird neu gesetzt."""

    def __init__(self, karten: KartenDienst | None = None, parent=None):
        super().__init__(parent)
        self.roh = ""
        self.fertig = False                             # beim Streamen fällt ein angefangenes „[[…“ weg
        self.karten = karten
        self.karte: KartenKasten | None = None
        self.teile: list[QWidget] = []
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(10)

    def setzen(self, text: str) -> None:
        self.roh = text
        marke = karte.markierung(text)
        neu = abschnitte(karte.ohne_markierung(text, streamt=not self.fertig))
        for i, (art, sprache, inhalt) in enumerate(neu):
            alt = self.teile[i] if i < len(self.teile) else None
            if not isinstance(alt, CodeKasten if art == "code" else MarkdownQuick):
                w = CodeKasten() if art == "code" else MarkdownQuick()
                if alt is None:
                    self.v.insertWidget(i, w)               # vor der Karte
                    self.teile.append(w)
                else:
                    self.v.replaceWidget(alt, w)
                    alt.deleteLater()
                    self.teile[i] = w
                alt = w
            if art == "code":
                alt.setzen(sprache, inhalt)
            elif alt.roh != inhalt:
                alt.setzen(inhalt)
        for w in self.teile[len(neu):]:
            self.v.removeWidget(w)
            w.deleteLater()
        del self.teile[len(neu):]
        if self.karte is not None and (marke is None or (self.karte.frage, self.karte.zoom_wunsch) != marke):
            self.v.removeWidget(self.karte)
            self.karte.deleteLater()
            self.karte = None
        if marke is not None and self.karte is None:
            self.karte = KartenKasten(*marke, self.karten)
            self.v.addWidget(self.karte)


class KiAvatar(QWidget):
    """Zeichen der Antwort: das Profilbild der Persönlichkeit rund im Glut-Ring, ohne Bild der Glut-Verlauf mit
    Funken. Das Bild gilt für alle Antworten des Fensters und wechselt in allen zugleich (bild_setzen)."""

    _alle: "weakref.WeakSet[KiAvatar]" = weakref.WeakSet()
    _quelle: tuple[str, int] = ("", 0)
    _bild: QPixmap | None = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 42)
        KiAvatar._alle.add(self)

    @classmethod
    def bild_setzen(cls, pfad: str, stand: int = 0) -> None:
        if (pfad, stand) == cls._quelle:
            return
        cls._quelle = (pfad, stand)
        pm = QPixmap(pfad) if pfad else QPixmap()
        cls._bild = None if pm.isNull() else pm.scaled(
            96, 96, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        for a in list(cls._alle):
            a.update()

    @classmethod
    def hat_bild(cls) -> bool:
        return cls._bild is not None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(4, 2, 32, 32)
        schein = QRadialGradient(QPointF(r.center().x(), r.center().y() + 3), 21)
        schein.setColorAt(0.6, GF.farbe("cyan", 70))
        schein.setColorAt(1.0, GF.farbe("cyan", 0))
        p.fillRect(self.rect(), schein)
        bild = KiAvatar._bild
        if bild is None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(GF.verlauf_farbe(r))
            p.drawRoundedRect(r, 10, 10)
            ikon_malen(p, "spark", QRectF(r.center().x() - 8, r.center().y() - 8, 16, 16), QColor("#ffffff"))
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(GF.farbe("flaeche_hoch"))
        p.drawEllipse(r)
        weg = QPainterPath()
        weg.addEllipse(r)
        p.save()
        p.setClipPath(weg)
        quelle = QRectF((bild.width() - bild.height()) / 2 if bild.width() > bild.height() else 0,
                        (bild.height() - bild.width()) / 2 if bild.height() > bild.width() else 0,
                        min(bild.width(), bild.height()), min(bild.width(), bild.height()))
        p.drawPixmap(r, bild, quelle)
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(GF.verlauf_farbe(r)), 1.8))
        p.drawEllipse(r.adjusted(0.4, 0.4, -0.4, -0.4))


class NutzerAvatar(QWidget):
    def __init__(self, buchstabe: str, parent=None):
        super().__init__(parent)
        self.buchstabe = buchstabe
        self.setFixedSize(32, 32)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(GF.farbe("flaeche_hoch"), 1))
        p.setBrush(GF.farbe("flaeche_hell"))
        p.drawRoundedRect(r, 10, 10)
        schrift = GF.schrift(10)
        schrift.setWeight(QFont.Weight.DemiBold)
        p.setFont(schrift)
        p.setPen(GF.farbe("text"))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.buchstabe)


class KiBlockQuick(GF.KiBlock):
    """Antwort wie gui_fenster.KiBlock: Avatar links, darüber Name und Modell, Text in Abschnitten,
    Kopieren und Vorlesen als Symbole."""

    def __init__(self, name: str, modell: str = "", parent=None, karten: KartenDienst | None = None):
        super().__init__(parent)
        v = self.layout()
        alt = self.text
        self.text = AntwortFlaeche(karten)
        v.replaceWidget(alt, self.text)
        alt.deleteLater()
        for attr, ikon, text, tipp in (("gedanken_knopf", "brain", "Gedanken", "Gedanken zeigen"),
                                       ("kopieren", "copy", "", "Kopieren"), ("vorlesen", "speaker", "", "Vorlesen")):
            alt = getattr(self, attr)
            neu = WerkzeugKnopf(ikon, text, tipp, hoehe=30)
            neu.hide()
            v.replaceWidget(alt, neu)                  # sucht auch in den Unter-Layouts
            alt.deleteLater()
            setattr(self, attr, neu)
        self.gedanken_knopf.clicked.connect(self._gedanken_umschalten)
        self.kopieren.clicked.connect(self._kopieren)
        self.vorlesen.clicked.connect(lambda: self.vorlesen_wunsch.emit(self))
        self.leiste.setSpacing(2)

        teile = []
        while v.count():
            teile.append(v.takeAt(0))
        koerper = QVBoxLayout()
        koerper.setSpacing(6)
        meta = QHBoxLayout()
        meta.setSpacing(8)
        self.name = QLabel(name)
        schrift = GF.schrift(10)
        schrift.setWeight(QFont.Weight.DemiBold)
        self.name.setFont(schrift)
        self.name.setStyleSheet(f"color: {design.FARBE['text']}; background: transparent;")
        meta.addWidget(self.name)
        self.modell = QLabel(modell)
        self.modell.setFont(GF.schrift(8.5))
        self.modell.setStyleSheet(f"color: {design.FARBE['blass']}; border: 1px solid {design.FARBE['rand']}; "
                                  "border-radius: 6px; padding: 0 6px; background: transparent;")
        self.modell.setVisible(bool(modell))
        meta.addWidget(self.modell)
        meta.addStretch(1)
        koerper.addLayout(meta)
        for teil in teile:
            if teil.widget() is not None:
                koerper.addWidget(teil.widget())
            elif teil.layout() is not None:
                koerper.addLayout(teil.layout())
        zeile = QHBoxLayout()
        zeile.setContentsMargins(0, 0, 0, 0)
        zeile.setSpacing(10)
        zeile.addWidget(KiAvatar(), 0, Qt.AlignmentFlag.AlignTop)
        zeile.addLayout(koerper, 1)
        v.addLayout(zeile)

    def abschliessen(self, sauber: str | None) -> None:
        self.text.fertig = True
        super().abschliessen(sauber)

    def _antwort_knopf(self, text: str) -> QAbstractButton:
        """Antwort zum Anklicken als Pille in der Akzentfarbe."""
        k = WerkzeugKnopf("", text, "Als Antwort senden")
        k.an = True
        return k

    def _kopieren(self):
        QApplication.clipboard().setText(karte.ohne_markierung(self.antwort))
        self.kopieren.ikon = "check"
        self.kopieren.toene = (GF.farbe("ok"), GF.farbe("ok"))
        self.kopieren.update()
        GF.QTimer.singleShot(1500, self._kopiert_zurueck)

    def _kopiert_zurueck(self) -> None:
        self.kopieren.ikon = "copy"
        self.kopieren.toene = None
        self.kopieren.update()

    def liest(self, an: bool) -> None:
        self.vorlesen.ikon = "stop" if an else "speaker"
        self.vorlesen.an = an
        self.vorlesen.setToolTip("Vorlesen anhalten" if an else "Vorlesen")
        self.vorlesen.update()


class NutzerBlaseQuick(QWidget):
    """Nachricht des Nutzers: rechts, Glut-Blase mit kleiner Ecke unten rechts, daneben der eigene Buchstabe."""

    def __init__(self, text: str, buchstabe: str, parent=None):
        super().__init__(parent)
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(0, 6, 0, 6)
        zeile.setSpacing(10)
        zeile.addStretch(1)
        self.blase = QWidget()
        self.blase.paintEvent = self._malen
        innen = QVBoxLayout(self.blase)
        innen.setContentsMargins(16, 10, 16, 10)
        self.text = GF.label(text, 11, "text")
        self.text.setFont(GF.schrift_rolle("du"))
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setMaximumWidth(min(620, int(GF.SPALTE * 0.85)))
        innen.addWidget(self.text)
        zeile.addWidget(self.blase)
        zeile.addWidget(NutzerAvatar(buchstabe), 0, Qt.AlignmentFlag.AlignTop)

    def _malen(self, _):
        p = QPainter(self.blase)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.blase.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        form = QPainterPath()
        form.addRoundedRect(r, 18, 18)
        ecke = QPainterPath()                          # kleine Ecke unten rechts
        ecke.addRect(QRectF(r.right() - 18, r.bottom() - 18, 18, 18))
        klein = QPainterPath()
        klein.addRoundedRect(QRectF(r.right() - 36, r.bottom() - 36, 36, 36), 6, 6)
        form = form.subtracted(ecke).united(klein.intersected(ecke))
        verlauf = GF.QLinearGradient(r.topLeft(), r.bottomRight())
        verlauf.setColorAt(0.0, GF.farbe("cyan", 43))
        verlauf.setColorAt(1.0, GF.farbe("lila", 23))
        p.fillPath(form, GF.farbe("flaeche"))
        p.fillPath(form, verlauf)
        p.setPen(QPen(GF.farbe("cyan", 77), 1))
        p.drawPath(form)


class ChatQuick(GF.ChatSeite):
    """Chat aus gui_fenster; Gruß und Vorschläge des leeren Chats sind QML. Leer: Gruß und Vorschläge in der Mitte
    über einer treibenden Aurora, die Eingabe steht wie im Gespräch unten."""

    AURORA_MS = 50                                     # Takt der Aurora, nur solange der Chat leer und sichtbar ist
    AURORA_S = 16.0                                    # so lange dauert ein Hin und Her

    def __init__(self, fenster):
        self._nachladen = False
        super().__init__(fenster)
        v = self.layout()
        eingabe, vorschlaege = self.eingabe.parentWidget(), self.vorschlaege.parentWidget()
        while v.count():
            v.takeAt(0)
        for w, dehnen in ((self.oben, 1), (self.gruss, 0), (vorschlaege, 0), (self.unten, 1), (self.rollen, 20),
                          (eingabe, 0), (self.hinweis, 0)):
            v.addWidget(w, dehnen)
        self._aurora = GF.QTimer(self)
        self._aurora.timeout.connect(self.update)
        self.leer(True)
        self.ablage = AblageHinweis(self)
        self.ablage.abgelegt.connect(self._abgelegt)
        self.setAcceptDrops(True)
        for teil in (self.gruss, self.vorschlaege):    # Dateien über dem Gruß landen auch in der Ablage
            teil.ansicht.setAcceptDrops(False)
        self.eingabe.stopp.connect(fenster.stoppen)
        self.eingabe.denken_waehlen.connect(fenster.denken_setzen)

    def _eingabe_bauen(self) -> EingabeQuick:
        return EingabeQuick()

    def _ki_block_bauen(self) -> KiBlockQuick:
        """Frische Antworten tragen das Modell; beim Nachladen eines Verlaufs ist es nicht bekannt."""
        z = self.fenster._letzter_zustand
        modell = "" if self._nachladen else str(z.get("modell_name") or "")
        return KiBlockQuick(self.fenster.persona_name, modell, karten=self.fenster.karten())

    def _nutzer_blase_bauen(self, text: str) -> QWidget:
        name = str((self.fenster._letzter_zustand.get("profil") or {}).get("name") or "").strip()
        return NutzerBlaseQuick(text, _buchstabe(name, "D"))

    def verlauf(self, eintraege: list) -> None:
        self._nachladen = True
        try:
            super().verlauf(eintraege)
        finally:
            self._nachladen = False

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            self.ablage.setGeometry(self.rect().adjusted(10, 10, -10, -10))
            self.ablage.show()
            self.ablage.raise_()
            e.acceptProposedAction()

    def _abgelegt(self, pfade: list) -> None:
        for pfad in pfade:
            self.eingabe._anhaengen(pfad)
        self.eingabe.feld.setFocus()

    def _gruss_bauen(self) -> QWidget:
        f = self.fenster
        teil = f._teil(QuickTeil(GRUSS_QML, f._bruecke()))
        teil.setFixedHeight(round(280 * design.faktor()))
        return teil

    def _vorschlaege_bauen(self) -> QWidget:
        f = self.fenster
        teil = f._teil(QuickTeil(VORSCHLAEGE_QML, f._bruecke()))
        teil.setFixedHeight(round(150 * design.faktor()))
        return teil

    def leer(self, ja: bool) -> None:
        super().leer(ja)
        self.hinweis.setVisible(True)
        if hasattr(self, "_aurora"):
            if ja:
                self._aurora.start(self.AURORA_MS)
            else:
                self._aurora.stop()
            self.update()

    def hideEvent(self, e):
        if hasattr(self, "_aurora"):
            self._aurora.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if hasattr(self, "_aurora") and self.gruss.isVisible():
            self._aurora.start(self.AURORA_MS)

    def paintEvent(self, _):
        """Aurora hinter dem Gruß: zwei weiche Lichter in den Akzentfarben, die langsam treiben."""
        if not self.gruss.isVisible():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        mitte = self.gruss.geometry().center()
        w = design.faktor()
        phase = (time.monotonic() % self.AURORA_S) / self.AURORA_S * 2 * math.pi
        staerke = 46 if design.ist_hell() else 82
        for farbname, dx, dy, r, versatz in (("cyan", -190, -10, 300, 0.0), ("lila", 170, 50, 270, 2.1)):
            x = mitte.x() + (dx + 36 * math.sin(phase + versatz)) * w
            y = mitte.y() + (dy + 22 * math.cos(phase * 0.8 + versatz)) * w
            licht = QRadialGradient(QPointF(x, y), r * w)
            licht.setColorAt(0.0, GF.farbe(farbname, staerke))
            licht.setColorAt(0.45, GF.farbe(farbname, staerke // 3))
            licht.setColorAt(1.0, GF.farbe(farbname, 0))
            p.fillRect(self.rect(), licht)

    def begruessung(self, modus: str, name: str) -> None:
        self.fenster._bruecke().gruss_setzen(modus, name)


class GuiQuick(GF.Fenster):
    """NemiCLI-Fenster: Rahmen und Seiten in Qt Quick, Chatverlauf und Eingabe aus gui_fenster."""

    def __init__(self, leitung):
        super().__init__(leitung)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.suche_fokus)
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.stoppen)
        self._esc.setEnabled(False)                    # nur während einer Antwort: dann hat ESC Vorrang
        self._akzent_pfad: str | None = None           # Bild, aus dem die Akzente zuletzt gelesen wurden
        self._akzent_offen: dict | None = None         # neue Akzente, die nach der laufenden Antwort gelten
        self._umbau_offen: bool | None = None          # anstehender Neubau: in Hell (True) oder Dunkel (False)
        self.farben_aus_bild = False                   # erst beim echten Start (starten) eingeschaltet

    def ereignis(self, ev: dict) -> None:
        if ev.get("t") == "einstellungen":                # vor fuellen(…) in super(): Bereiche und Seiten
            self._bruecke().einstell_quellen(ev.get("gruppen"), ev.get("seiten"))
        super().ereignis(ev)
        t = ev.get("t")
        b = self._bruecke()
        if t in ("state", "profilbild"):
            pfad, stand = _bild_daten(ev.get("bild"))
            KiAvatar.bild_setzen(pfad, stand)
            b.leiste_setzen(bild=_bild_url(pfad, stand))
            self._farben_aus_bild(pfad)
        if t == "state":
            b.kopf_setzen(modell=str(ev.get("modell_name") or ev.get("model") or ""),
                          modus_text=str(ev.get("modus") or ""))
            b.sprueche_setzen(ev.get("sprueche") or [])
            self.chat.eingabe.denken_setzen(str(ev.get("staerke") or ""), ev.get("staerken") or [])
        elif t == "karte_ort":
            self.karten().ort_gekommen(ev)
        elif t == "kacheln":
            self.karten().kacheln_gekommen(ev)
        elif t == "busy":
            b.kopf_setzen(art="arbeitet" if ev.get("on") else "ok")
            self._esc.setEnabled(bool(ev.get("on")))
            if not ev.get("on"):
                if self._akzent_offen is not None:
                    self._akzent_uebernehmen()
                if self._umbau_offen is not None:
                    GF.QTimer.singleShot(0, self, self._umbauen)
        elif t == "modelle":
            b.modelle_setzen(ev.get("liste") or [])
        elif t == "kontext":
            b.kopf_setzen(kontext=_kontext_anzeige(ev.get("genutzt"), ev.get("max")))
        elif t == "modus_stand":
            rest = ev.get("rest")
            text = str(ev.get("text") or "")
            if isinstance(rest, int) and not isinstance(rest, bool):
                text += f" · {rest // 60}:{rest % 60:02d}"          # Zünder: so lange bleibt Auto noch an
            b.kopf_setzen(modus_text=text, modus_key=str(ev.get("key") or ""),
                          modi=[m for m in ev.get("modi") or [] if isinstance(m, list) and len(m) == 2])

    def _farben_aus_bild(self, pfad: str) -> None:
        """Akzente aus dem Bild der Persönlichkeit; ein neues Bild färbt das Fenster neu – nie mitten in einer
        Antwort. Ohne Bild oder ohne kräftige Farbe gelten die Akzente des Schemas."""
        if pfad == self._akzent_pfad or not self.farben_aus_bild:
            return
        self._akzent_pfad = pfad
        import bildfarben
        neu = (bildfarben.akzente(pfad) if pfad else None) or {}
        if neu == design.AKZENT:
            return
        self._akzent_offen = neu
        if not self.beschaeftigt:
            self._akzent_uebernehmen()

    def _akzent_uebernehmen(self) -> None:
        neu, self._akzent_offen = self._akzent_offen or {}, None
        if design.akzent_setzen(neu):
            self.leitung.senden({"op": "akzent", "farben": neu})          # merkt die Sitzung für den nächsten Start
            if self._umbau_offen is None:
                self._umbau_offen = design.ist_hell()
            GF.QTimer.singleShot(0, self, self._umbauen)

    def _umbauen(self) -> None:
        """Anstehenden Neubau ausführen – nie während einer Antwort: Text und offene Nachfrage gingen verloren.
        Dann holt ihn das Ende der Antwort nach."""
        if self._umbau_offen is None or self.beschaeftigt:
            return
        hell, self._umbau_offen = self._umbau_offen, None
        if neu_bauen(self, hell) is None:              # nicht gelungen: der Schalter zeigt wieder das Alte
            self._bruecke().kopf_setzen(hell=design.ist_hell())

    def getrennt(self) -> None:
        super().getrennt()
        self._bruecke().kopf_setzen(art="aus")
        self._esc.setEnabled(False)
        self.chat.eingabe.knopf.setEnabled(False)

    def senden(self, text: str) -> None:
        """Wie gui_fenster; im Bild-Modus mit der Anzahl Bilder – danach ist der Bild-Modus wieder aus."""
        e = self.chat.eingabe
        self.seite("chat")
        auftrag = {"op": "senden", "text": text, "modus": self.modus_wert}
        if e.bild_an:
            auftrag["bilder"] = e.bild_anzahl
            e.bild_setzen(False)
        self.leitung.senden(auftrag)

    def stoppen(self) -> None:
        """Stopp-Knopf oder ESC während einer Antwort: Not-Stopp der Sitzung wie ESC im Terminal."""
        if self.beschaeftigt:
            self.leitung.senden({"op": "stopp"})

    def denken_setzen(self, wert: str) -> None:
        """Denkstufe aus der Eingabeleiste: nur eine angebotene, nicht die aktive."""
        e = self.chat.eingabe
        if wert != e.staerke and any(s["wert"] == wert for s in e.staerken):
            self.leitung.senden({"op": "staerke", "wert": wert})

    def arbeitsmodus_menue(self, modi: list, aktiv: str, punkt: QPoint) -> QMenu | None:
        """Arbeitsmodus unter dem Status: entscheidet, was ohne Rückfrage passieren darf."""
        if not modi:
            return None
        menue = QMenu(self)
        menue.setStyleSheet(menue_stil())
        menue.addAction("ARBEITSMODUS").setEnabled(False)
        for key, text in modi:
            eintrag = menue.addAction(("✓   " if key == aktiv else "     ") + str(text))
            eintrag.triggered.connect(lambda _=False, k=key: self.leitung.senden({"op": "arbeitsmodus", "key": k}))
        menue.popup(self.kopf.ansicht.mapToGlobal(punkt))
        self._menue = menue
        return menue

    def modell_menue(self, liste: list[dict], punkt: QPoint) -> QMenu:
        """Modellmenü unter dem Knopf: nach Gruppen, das aktive mit Haken; Weiteres über /model im Terminal."""
        menue = QMenu(self)
        menue.setStyleSheet(menue_stil())
        gruppe = None
        for m in liste:
            if m["gruppe"] != gruppe:
                gruppe = m["gruppe"]
                menue.addAction(gruppe.upper()).setEnabled(False)
            eintrag = menue.addAction(("✓   " if m["aktiv"] else "     ") + m["text"])
            eintrag.triggered.connect(lambda _=False, ref=m["ref"]: self._bruecke().modellWaehlen(ref))
        menue.addSeparator()
        menue.addAction("Weitere Modelle: /model im Terminal").setEnabled(False)
        menue.popup(self.kopf.ansicht.mapToGlobal(punkt))
        self._menue = menue
        return menue

    def hell_umschalten(self) -> None:
        """Hell/Dunkel: merken (Config gui_hell über die Sitzung) und das Fenster in den neuen Farben neu bauen."""
        hell = not (design.ist_hell() if self._umbau_offen is None else self._umbau_offen)
        self.leitung.senden({"op": "hell", "an": hell})
        self._umbau_offen = hell
        self._bruecke().kopf_setzen(hell=hell)         # der Schalter zeigt die Wahl auch, wenn sie noch wartet
        self._umbauen()

    def suche_fokus(self) -> None:
        """Strg+K: in die Suche der Chatliste (klappt die Seitenleiste dafür auf)."""
        if not self.leiste.isVisible():
            self.leiste_umschalten(True)
        self.leiste.ansicht.setFocus()
        self._bruecke().sucheFokus.emit()

    def karten(self) -> KartenDienst:
        if not hasattr(self, "_karten"):
            self._karten = KartenDienst(lambda auftrag: self.leitung.senden(auftrag), self)
        return self._karten

    def _bruecke(self) -> Bruecke:
        if not hasattr(self, "bruecke"):
            self.warnungen: list[str] = []
            self.bruecke = Bruecke(self)
        return self.bruecke

    def _teil(self, teil: QuickTeil) -> QuickTeil:
        self.warnungen += teil.warnungen
        return teil

    # -- Bau-Haken -----------------------------------------------------------------------
    def _leiste_bauen(self) -> QWidget:
        leiste = self._teil(LeisteQuick(self._bruecke(), self))
        leiste.setFixedWidth(min(380, max(260, round(280 * design.faktor()))))
        return leiste

    def _kopf_bauen(self) -> QWidget:
        self.kopf = self._teil(QuickTeil(KOPF_QML, self._bruecke(), self))
        self.kopf.setFixedHeight(round(56 * design.faktor()))
        return self.kopf

    def _chat_bauen(self) -> GF.ChatSeite:
        return ChatQuick(self)

    def _seiten_bauen(self) -> list[QWidget]:
        b = self._bruecke()
        self.seiten = self._teil(QuickTeil(SEITEN_QML, b))
        self.galerie = _Seite(b.galerie_fuellen)
        self.skills = _Seite(b.skills_fuellen)
        self.personas = _Seite(b.personas_fuellen)
        self.einstellungen = _Seite(b.einstellungen_fuellen)
        return [self.seiten]

    def _seite_zeigen(self, name: str) -> None:
        if name not in SEITEN:
            raise KeyError(name)
        self.stapel.setCurrentWidget(self.chat if name == "chat" else self.seiten)
        self._bruecke().seite_setzen(name)

    def _status_setzen(self, text: str) -> None:
        self._bruecke().kopf_setzen(status=text)

    # -- Aktionen ------------------------------------------------------------------------
    def leiste_umschalten(self, auf: bool) -> None:
        self.leiste.setVisible(auf)
        self._bruecke().leiste_setzen(offen=auf)

    def modus(self, wert: str) -> None:
        super().modus(wert)
        self._bruecke().kopf_setzen(modus=wert)

    def _speicher_zeigen(self, token) -> None:
        """Balken des Einlese-Speichers; ohne Embedding-Modell (None) unsichtbar."""
        if token is None:
            self._bruecke().kopf_setzen(speicher={"an": False, "anteil": 0.0, "text": "", "farbe": "", "tipp": ""})
            return
        import einlesen
        t = min(int(token), einlesen.VOLL)
        self._bruecke().kopf_setzen(speicher={
            "an": True, "anteil": t / einlesen.VOLL, "text": einlesen.zeichen(t).strip(), "farbe": einlesen.farbe(t),
            "tipp": f"Einlese-Speicher: {einlesen.kurz(t)}. /einlesen arbeitet ihn ab."})

    def paintEvent(self, _):
        # dasselbe Leuchten wie gui_fenster.Fenster; die QML-Teile darüber sind durchsichtig
        p = QPainter(self)
        w, h = self.width(), self.height()
        licht = QRadialGradient(QPointF(w * 0.78, -h * 0.12), max(w, h) * 0.62)
        licht.setColorAt(0.0, GF.farbe("cyan", 30))
        licht.setColorAt(0.5, GF.farbe("lila", 12))
        licht.setColorAt(1.0, GF.farbe("grund", 0))
        p.fillRect(self.rect(), licht)


def menue_stil() -> str:
    f = design.FARBE
    return (f"QMenu {{ background: {f['flaeche']}; border: 1px solid {f['rand']}; border-radius: 12px; "
            f"padding: 6px; color: {f['text']}; font-size: {design.css_px(14)}px; }}"
            f"QMenu::item {{ padding: 8px 22px 8px 12px; border-radius: 8px; }}"
            f"QMenu::item:selected {{ background: {f['flaeche_hell']}; }}"
            f"QMenu::item:disabled {{ color: {f['blass']}; font-size: {design.css_px(11)}px; padding: 8px 12px 4px; }}"
            f"QMenu::separator {{ height: 1px; background: {f['rand']}; margin: 6px 8px; }}")


_OFFEN: list = []                                     # das gezeigte Fenster (ein neu gebautes braucht eine Referenz)


def _abhaengen(fenster, leitung) -> None:
    for signal, ziel in ((leitung.ereignis, fenster.ereignis), (leitung.getrennt, fenster.getrennt)):
        try:
            signal.disconnect(ziel)
        except (RuntimeError, TypeError):
            pass


def neu_bauen(alt: GuiQuick, hell: bool) -> GuiQuick | None:
    """Dasselbe Fenster in den Farben von Hell bzw. Dunkel: neu aufbauen, Verlauf und Zustand holt es sich aus
    der Sitzung. Gelingt das nicht, bleibt das alte."""
    vorher = dict(design.FARBE)
    design.hell_setzen(hell)
    app = QApplication.instance()
    GF.app_farben(app)
    try:
        neu = GuiQuick(alt.leitung)
    except Exception as e:
        neu, fehler = None, str(e)
    else:
        fehler = " | ".join(neu.warnungen)
    if neu is None or fehler:
        quickbasis.vermerken(f"GUI: Hell/Dunkel nicht umgebaut: {fehler}"[:800])
        if neu is not None:
            _abhaengen(neu, alt.leitung)
            neu.deleteLater()
        design.FARBE.clear()
        design.FARBE.update(vorher)
        GF.app_farben(app)
        return None
    _abhaengen(alt, alt.leitung)
    if alt.kugelform is not None:
        GF.kugel_anhaengen(neu)
    neu.farben_aus_bild = alt.farben_aus_bild
    neu._akzent_pfad = alt._akzent_pfad                # schon gelesen: das neue Fenster färbt nicht noch einmal
    neu.setGeometry(alt.geometry())
    import fensterlage
    fensterlage.merken(neu, "NemiCLI.GUI")
    if alt.isMaximized():
        neu.showMaximized()
    else:
        neu.show()
    neu.leiste_umschalten(alt.leiste.isVisible())
    neu.modus(alt.modus_wert)
    neu.chat.eingabe.entwurf_setzen(alt.chat.eingabe.entwurf())
    if alt.chat.eingabe.feld.hasFocus():
        neu.chat.eingabe.feld.setFocus()
    GF._dunkler_rahmen(neu)
    _OFFEN[:] = [neu]
    alt.umbau = True
    alt.close()
    alt.deleteLater()
    if neu.kugelform is not None:
        neu.kugelform.melden()                         # das alte Fenster hat sich beim Schließen abgemeldet
    return neu


def starten() -> int:
    if config_hell():
        design.hell_setzen(True)
    if farben_aus_bild():                                # die zuletzt gemerkten Akzente: kein Umfärben beim Start
        try:
            import config
            design.akzent_setzen(config.load().get("gui_akzent"))
        except Exception:
            pass
    app = GF.app_vorbereiten()
    leitung = GF.leitung_oeffnen()
    if leitung is None:
        return 1
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("gui_fenster_alt"):
        try:
            neu = GuiQuick(leitung)
            if neu.warnungen:
                quickbasis.vermerken("GUI: Qt-Quick-Fenster nicht geladen, bisheriges: "
                                     + " | ".join(neu.warnungen)[:800])
                _abhaengen(neu, leitung)
                neu.deleteLater()
            else:
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"GUI: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = GF.Fenster(leitung)
    import fensterlage
    fensterlage.anwenden(fenster, "NemiCLI.GUI")
    GF._dunkler_rahmen(fenster)
    GF.kugel_anhaengen(fenster)
    fenster.farben_aus_bild = farben_aus_bild()
    fenster.show()
    _OFFEN[:] = [fenster]
    return app.exec()


def farben_aus_bild() -> bool:
    """Akzente aus dem Bild der Persönlichkeit (Config gui_farben_aus_bild, Vorgabe an)."""
    try:
        import config
        return config.load().get("gui_farben_aus_bild", True) is not False
    except Exception:
        return True


def config_hell() -> bool:
    """Hell gewählt (Config gui_hell) und das Farbschema hat ein helles Gegenstück."""
    try:
        import config
        return bool(config.load().get("gui_hell")) and design.hell_moeglich()
    except Exception:
        return False
