"""charakter_quick.py – 🎭 Charakter-Fenster (/charakter) in Qt Quick; Aussehen in ui/qml/CharakterFenster.qml.

Gleiche Seiten und Abläufe wie charakter_fenster.py: Übersicht der Charaktere mit den Funktionen für den aktiven,
🎲 Zufall, ⚡ Schnell (Person, Aussehen, Wesen, Varianten, Name – mit Schritt-Leiste, Steckbrief und 💬 Gespräch) und
💬 Frei mit der KI. Der Zustand liegt in der Brücke; QML zeigt die fertige Ansicht und meldet Klicks und Eingaben.
Die Arbeit (KI, Krea, Speichern ins Profil) macht die Sitzung. Rückfall: Config `charakter_fenster_alt` oder ein
QML-Fehler.
"""
from __future__ import annotations

import html
import time
from pathlib import Path

from PySide6.QtCore import Property, QEvent, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QInputDialog, QWidget

import charakter_fenster as CF
import charaktergalerie as CG
import design as D
import quickbasis

QML_DATEI = "CharakterFenster.qml"
TITEL = "NemiCLI – Charakter"
SEITEN = ("zentrale", "start", "person", "aussehen", "eig", "vorschlaege", "ansehen", "namen", "frei")
SCHRITT_VON = {"person": 0, "aussehen": 1, "eig": 2, "vorschlaege": 3, "ansehen": 3, "namen": 4}
WAHL_FELDER = tuple(f for f in CG.AUSWAHL_FELDER if f != "koerperform")
FARBEN = {"haar_farbe": CG.HAAR_FARBEN, "augen_farbe": CG.AUGEN_FARBEN}
ANSEHEN_FELDER = (("name", "Name", False, ""), ("kurz", "Kurzbeschreibung", False, "4–10 Worte"),
                  ("wesen", "Wesen", True, "wie die Persönlichkeit redet und was sie ausmacht"),
                  ("geschichte", "Geschichte", True, "Herkunft, Werdegang, was die Person erlebt hat"),
                  ("kern", "Aussehen (englisch, fürs Bild)", True, "Haare, Augen, Gesicht, Körper – ohne Kleidung"),
                  ("outfit", "Kleidung (englisch, fürs Bild)", False, "was die Figur trägt"),
                  ("stil", "Bildstil (englisch)", False, "Licht, Stimmung"))
SICHTBAR = {"zufall": ("name", "kurz", "wesen", "geschichte", "kern", "outfit", "stil"),
            "vorschlag": ("kurz", "wesen", "geschichte", "kern", "outfit", "stil"),
            "bestehend": ("kern", "stil")}
UEBERNEHMEN = {"zufall": "✅  Übernehmen", "vorschlag": "→  Name wählen", "bestehend": "💾  Speichern"}
ZENTRALE = (
    ("🧬 Kern – alles am Körper, ohne Kleidung", (
        ("kern_aendern", "✏️", "Kern & Sprechweise ändern", "Kern-Fenster: alles direkt bearbeiten"),
        ("sperre", "🔒", "Sperren", "Gesperrt ändert eine KI den Kern nur nach deinem Ja"),
        ("kern_zurueck", "⏪", "Früheren zurückholen", "Den vorigen Kern wiederherstellen"))),
    ("🎨 Aussehen & Wesen", (
        ("kopf", "🙂", "Kopf-Editor", "Neue Gesichts-Varianten – ein Klick übernimmt Kern und Seed"),
        ("aussehen", "🎨", "Aussehen, Stil & Seed", "Mit Vorschau, erst 💾 Speichern übernimmt"),
        ("bearbeiten", "📝", "Name, Wesen & Ton", "Im Terminal: Name, Kurzbeschreibung, Geschlecht, Tonfall und Zeilen"))),
    ("📁 Mehr", (
        ("eigenes", "🗝️", "Eigener Bereich", "Wo die KI ihre Notizen und Ideen ablegt"),
        ("datei", "📄", "Charakter-Datei", "Seed, Stil, Outfits, Posen, Regeln im Editor"),
        ("handy", "📱", "Fürs Handy", "Als Datei für die NemiCLI-App exportieren"),
        ("kopie", "📋", "Kopie", "Als Kopie anlegen"),
        ("loeschen", "🗑", "Löschen", "Mit Rückfrage – Chats und Bilder werden beiseitegelegt"))))
HILFE = {was: hilfe for _, reihe in ZENTRALE for was, _, _, hilfe in reihe}


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad and Path(pfad).is_file() else ""


def optionen() -> dict:
    """Was sich im Fenster nicht ändert: Auswahllisten, Farbtupfer, Knopf-Reihen, Schriftgrößen."""
    return {
        "wahl": {f: ["– egal –", *CG.AUSWAHL_FELDER[f]] for f in WAHL_FELDER},
        "farben": {f: [{"hex": h, "name": de} for de, h, _ in t] for f, t in FARBEN.items()},
        "frei_geschlecht": ["– wer? –", *(f"{s} {t}" for _, s, t in CF.GESCHLECHT_KNOEPFE)],
        "steckbrief": [{"key": k, "titel": t, "hinweis": h} for k, (t, h) in CG.STECKBRIEF.items()],
        "schritte": list(CF.SCHRITTE),
        "geschlecht": [{"key": k, "titel": f"{s}  {t}"} for k, s, t in CF.GESCHLECHT_KNOEPFE],
        "wer": [{"key": k, "titel": f"{s}  {t}"} for k, s, t in CF.ZUFALL_KNOEPFE],
        "anzahlen": list(CG.ZUFALL_ANZAHLEN),
        "formen": list(CG.KOERPERFORMEN),
        "zentrale": [{"titel": t, "knoepfe": [w for w, *_ in reihe]} for t, reihe in ZENTRALE],
        "ansehen": [{"feld": f, "titel": t, "mehrzeilig": m, "hinweis": h, "funke": f != "name"}
                    for f, t, m, h in ANSEHEN_FELDER],
        "anzahl_namen": CG.ANZAHL_NAMEN,
        "zufall_hinweis": (f"Leer = zufällig zwischen {CG.ZUFALL_ALTER[0]} und {CG.ZUFALL_ALTER[1]} · nur „von“ = "
                           f"genau dieses Alter · immer ab {CG.ALTER_MIN}."),
        "varianten": f"✨  {CG.ANZAHL_VORSCHLAEGE} Varianten erschaffen",
        "seed_max": CG.SEED_MAX, "max_wuensche": CG.MAX_WUENSCHE, "max_idee": CG.MAX_IDEE,
        "px_ki": D.px("ki"), "px_du": D.px("du"),
    }


class Bruecke(QObject):
    standGeaendert = Signal()
    figurenGeaendert = Signal()
    kartenGeaendert = Signal()
    kategorienGeaendert = Signal()
    feldNeu = Signal(str, str)                  # Python setzt ein Eingabefeld: QML trägt es ein
    fokus = Signal(str)

    def __init__(self, fenster=None):
        super().__init__()
        self.fenster = fenster
        self.leitung = None
        self.seite = "zentrale"
        self.texte: dict[str, str] = {}
        self.vorschlaege: list[dict] = []
        self.vorschlag_nr = 0
        self.kategorien: dict[str, list[str]] = {}
        self.max_eig = CG.MAX_EIGENSCHAFTEN
        self.alter_min, self.alter_max = CG.ALTER_MIN, CG.ALTER_MAX
        self.auswahl = {"geschlecht": "", "alter": 25, "aussehen": {}, "eigenschaften": [], "idee": ""}
        self.entwurf: dict = {}
        self.kennung = 0                         # zuletzt vergebene Kennung eines Entwurfs (entwurf["kennung"])
        self.art = "vorschlag"                 # zufall | vorschlag | bestehend
        self.zufall = {"wer": "", "anzahl": CF.ZUFALL_ANZAHL_START}
        self.im_ablauf = False                   # beim Erschaffen: Schritt-Leiste, Steckbrief, Gespräch
        self.bild = ""
        self.bild_nr = 0                         # gleiche Datei neu gemalt: QML lädt sie trotzdem neu
        self.laeuft = False
        self.status = ("", "dim")
        self.wahlwerte = {f: "" for f in WAHL_FELDER}
        self.farbwerte = {f: "" for f in FARBEN}
        self.form_fest = ""
        self.aussehen_g, self.aussehen_modus, self.aussehen_geaendert = "n", "neu", False
        self.namen_nr, self.namen_bisher, self.namen, self.name_wahl = 0, [], [], -1
        self.verlauf: list[dict] = []
        self.editor_nr = 0
        self.vor_ki: dict | None = None          # Stand vor der letzten Änderung der KI (↺)
        self.weg = "schnell"                     # zufall | schnell | frei
        self.frei_verlauf: list[dict] = []
        self.frei_nr = 0
        self.frei_vor: dict | None = None
        self.frei_geschlecht = ""
        self.aktiv: dict = {}
        self.wird_aktiv = ""                    # Schlüssel des angeklickten Charakters, bis die Sitzung ihn meldet
        self.figuren: list[dict] = []
        self.kopf_name = ""
        self.zuletzt_geholt = 0.0
        self.chat_offen = False
        self._chat = quickbasis.ListenModell(["inhalt", "ki", "zusatz"], self)
        self._frei_chat = quickbasis.ListenModell(["inhalt", "ki", "zusatz"], self)
        self._karten_modell = quickbasis.ListenModell(["schluessel", "titel", "kurz", "url", "leer"], self)
        self.zurueck_von_ansehen = "start"
        self.sichtbar = SICHTBAR["vorschlag"]
        self.aussehen_k_an = True
        self.funken_aus: set[str] = set()
        self._optionen = optionen()

    # -- Eigenschaften für QML -----------------------------------------------------------
    def _neu(self) -> None:
        self.standGeaendert.emit()

    def _schritt_jetzt(self) -> int | None:
        if (not self.im_ablauf or self.weg == "frei"
                or (self.seite == "aussehen" and self.aussehen_modus != "neu")):
            return None
        return SCHRITT_VON.get(self.seite)

    def _alter_wert(self) -> int:
        try:
            return int(self.texte.get("alter", "").strip())
        except ValueError:
            return 0

    def _person_ok(self) -> bool:
        return bool(self.auswahl["geschlecht"]) and self._alter_wert() >= self.alter_min

    def steckbrief(self) -> str:
        s, a = self.auswahl, self.auswahl.get("aussehen") or {}

        def farbe_html(hexwert: str, tabelle) -> str:
            return (f"<span style='color:{hexwert}'>●</span> {html.escape(CG.farbe_anzeige(hexwert, tabelle))}"
                    if hexwert else "")

        g = {"w": "♀ Weiblich", "m": "♂ Männlich", "n": "⚧ Nichtbinär"}.get(s.get("geschlecht", ""), "–")
        alter = self._alter_wert()
        zeilen = [f"<b>{g}</b>" + (f" · {alter} Jahre" if alter else "")]
        haar = " ".join(x for x in (html.escape(a.get("haar_laenge", "")), html.escape(a.get("haar_art", "")),
                                    farbe_html(a.get("haar_farbe", ""), CG.HAAR_FARBEN)) if x)
        zeilen.append("💇 " + (haar or "<i>egal</i>"))
        zeilen.append("👁 " + (farbe_html(a.get("augen_farbe", ""), CG.AUGEN_FARBEN) or "<i>egal</i>"))
        koerper = [f"{titel} {' '.join(a[f] for f in felder if a.get(f))}"
                   for titel, felder in (("Busen", ("busen_groesse", "busen_form")), ("Brust", ("brust",)),
                                         ("Taille", ("taille",)), ("Po", ("po_groesse", "po_form", "po_spannung")))
                   if any(a.get(f) for f in felder)]
        zeilen.append("🧍 " + (html.escape(" · ".join(koerper)) or "<i>egal</i>"))
        if a.get("koerperform"):
            zeilen.append(f"Körperform: <b>{html.escape(a['koerperform'])}</b>")
        zeilen.append("✨ " + (html.escape(", ".join(s.get("eigenschaften") or [])) or "<i>noch keine</i>"))
        if s.get("idee"):
            zeilen.append("💭 " + html.escape(s["idee"]))
        return "<br>".join(zeilen)

    def _knoepfe(self) -> dict:
        a = self.aktiv
        gesperrt, vorher = bool(a.get("gesperrt")), int(a.get("vorher") or 0)
        k = {was: {"titel": f"{symbol}  {text}", "an": bool(a.get("name")), "tipp": hilfe}
             for _, reihe in ZENTRALE for was, symbol, text, hilfe in reihe}
        k["sperre"].update(titel="🔓  Entsperren" if gesperrt else "🔒  Sperren",
                           an=bool(a.get("kern") or a.get("sprechweise")))
        k["kern_zurueck"].update(titel=f"⏪  Früheren zurückholen ({vorher})", an=vorher > 0)
        for was in ("bearbeiten", "loeschen"):
            if a.get("eingebaut"):
                k[was].update(an=False, tipp="Die eingebaute Persönlichkeit ist schreibgeschützt – als Kopie anlegen "
                                             "geht.")
        k["datei"]["an"] = k["aussehen"]["an"] = bool(a.get("datei"))
        return k

    def _form_ansicht(self) -> tuple[str, str]:
        roh = self._aussehen_roh()
        for feld in (CG._NUR_W if self.aussehen_g == "m" else CG._NUR_M if self.aussehen_g == "w" else ()):
            roh[feld] = ""
        auto = CG.koerperform(roh)
        if self.form_fest:
            info = f"Von dir gewählt: {self.form_fest} – noch einmal anklicken = automatisch."
        elif auto:
            info = f"Automatisch aus deinen Angaben: {auto} – anklicken zum Ändern."
        else:
            info = "Wird aus Busen/Brust, Taille und Po errechnet – oder selbst anklicken."
        return self.form_fest or auto, info

    def _farb_ansicht(self, feld: str) -> dict:
        hexwert, tabelle = self.farbwerte[feld], FARBEN[feld]
        text = CG.farbe_anzeige(hexwert, tabelle)
        bekannt = hexwert in {h for _, h, _ in tabelle}
        return {"hex": hexwert, "anzeige": text if not hexwert or bekannt else f"{text} · {hexwert}"}

    def _ansicht(self) -> dict:
        jetzt = self._schritt_jetzt()
        a = self.aktiv
        name = str(a.get("name") or "")
        kern = str(a.get("kern") or "")
        info = ["🔒 gesperrt – eine KI ändert Kern und Sprechweise nur nach deinem Ja" if a.get("gesperrt")
                else "🔓 offen"]
        if a.get("sprechweise"):
            info.append(f"🗣 {a['sprechweise']}")
        if a.get("kleidung"):
            info.append(f"👗 Im Kern steht noch Kleidung ({', '.join(map(str, a['kleidung']))}) – beim Malen fällt sie "
                        "weg, bitte aus dem Kern nehmen")
        offen = [True, self._person_ok(), self._person_ok(), bool(self.vorschlaege),
                 self.art == "vorschlag" and bool(self.entwurf)]
        gezeigt, form_info = self._form_ansicht()
        n_eig = len(self.auswahl["eigenschaften"])
        g = self.auswahl["geschlecht"]
        pronomen = CF.PRONOMEN.get(g, CF.PRONOMEN[""])
        aussehen_pronomen = CF.PRONOMEN.get(self.aussehen_g, CF.PRONOMEN[""])
        namen_pronomen = CF.PRONOMEN.get(self.entwurf.get("geschlecht", ""), CF.PRONOMEN[""])
        return {
            "seite": SEITEN.index(self.seite),
            "kopf": f"🎭 Charakter · aktiv: {self.kopf_name}" if self.kopf_name else "🎭 Charakter",
            "status": self.status[0], "status_farbe": self.status[1], "laeuft": self.laeuft,
            "leiste_an": jetzt is not None,
            "schritte": [{"symbol": "✓" if jetzt is not None and i < jetzt else str(i + 1), "akzent": i == jetzt,
                          "offen": offen[i]} for i in range(len(CF.SCHRITTE))],
            "rechts_an": jetzt is not None and jetzt <= 3 and self.seite != "ansehen",
            "steckbrief": self.steckbrief(),
            "chat_offen": self.chat_offen, "rueck_an": self.vor_ki is not None,
            # Übersicht
            "fuer_titel": f"🎭 Für {name}" if name else "🎭 –",
            "kern_text": ((kern[:CF.KERN_ANZEIGE].rstrip() + " …") if len(kern) > CF.KERN_ANZEIGE else
                          kern or "– noch kein Kern – „Kern & Sprechweise ändern“ legt einen an."),
            "kern_tipp": kern if len(kern) > CF.KERN_ANZEIGE else "",
            "kern_info": "  ·  ".join(info),
            "knoepfe": self._knoepfe(),
            # Zufall
            "wer": self.zufall["wer"], "anzahl": self.zufall["anzahl"],
            # Person und Aussehen
            "geschlecht": g, "alter_titel": f"Wie alt soll {pronomen} sein?",
            "aussehen_titel": f"Wie soll {aussehen_pronomen} aussehen?",
            "wahl": {f: ([""] + list(CG.AUSWAHL_FELDER[f])).index(self.wahlwerte[f])
                     if self.wahlwerte[f] in CG.AUSWAHL_FELDER[f] else 0 for f in WAHL_FELDER},
            "farben": {f: self._farb_ansicht(f) for f in FARBEN},
            "busen_an": self.aussehen_g in ("w", "n"), "brust_an": self.aussehen_g in ("m", "n"),
            "form": gezeigt, "form_info": form_info,
            "aussehen_weiter": "→  Weiter" if self.aussehen_modus == "neu" else "✔  Aussehen übernehmen",
            # Wesen
            "eig": list(self.auswahl["eigenschaften"]),
            "eig_zaehler": f"{n_eig} von höchstens {self.max_eig} gewählt" + (" – mindestens eine" if not n_eig else ""),
            "eig_weiter_an": n_eig > 0 and not self.laeuft,
            # Ansehen
            "bild": (_url(self.bild) + f"#{self.bild_nr}") if _url(self.bild) else "",
            "sichtbar": list(self.sichtbar), "funken_aus": sorted(self.funken_aus),
            "aussehen_k_an": self.aussehen_k_an, "uebernehmen": UEBERNEHMEN.get(self.art, UEBERNEHMEN["vorschlag"]),
            # Namen
            "namen_titel": f"Wie soll {namen_pronomen} heißen?",
            "namen": [{"titel": (("🌈 " if n.get("art") == "frei" else "✨ ") + str(n["name"])) if n else "…",
                       "tipp": str(n.get("warum") or "") if n else "", "an": bool(n), "gewaehlt": i == self.name_wahl}
                      for i, n in enumerate((self.namen + [None] * CG.ANZAHL_NAMEN)[:CG.ANZAHL_NAMEN])],
            # Frei
            "frei_geschlecht": next((i + 1 for i, (k, _, _) in enumerate(CF.GESCHLECHT_KNOEPFE)
                                     if k == self.frei_geschlecht), 0),
            "frei_rueck_an": self.frei_vor is not None,
        }

    def _hol_figuren(self) -> list:
        raus = []
        for e in self.figuren:
            aktiv = bool(e.get("aktiv"))
            raus.append({"titel": ("✔ " if aktiv else "") + str(e.get("name") or "?"), "kurz": str(e.get("kurz") or ""),
                         "url": _url(str(e.get("bild") or "")), "leer": "🖼", "aktiv": aktiv, "neu": False,
                         "tipp": "Aktiv – spricht gerade" if aktiv else "Klick: aktiv machen"})
        raus.append({"titel": "Neu", "kurz": "erfinden lassen oder selbst erschaffen", "url": "", "leer": "➕",
                     "aktiv": False, "neu": True, "tipp": "Einen neuen Charakter anlegen"})
        raus.append({"titel": "Im Chat", "kurz": "leer anfangen, der Charakter entsteht beim Reden", "url": "", "leer": "💬",
                     "aktiv": False, "neu": True, "tipp": "Öffnet im Terminal einen frischen Chat ohne Charakter"})
        return raus

    def _hol_karten(self) -> list:
        return [{"titel": str(v.get("name") or "?") + (f", {v['alter']}" if v.get("zufall") and v.get("alter") else ""),
                 "kurz": str(v.get("kurz") or ""), "url": _url(str(v.get("bild") or "")),
                 "leer": "🎨\nwird gemalt …"} for v in self.vorschlaege]

    def _karten_neu(self) -> None:
        """Varianten-Karten angleichen: ein neues Bild meldet nur seine Zeile, eine neue Runde baut neu auf."""
        self._karten_modell.angleichen([{**k, "schluessel": f"{self.vorschlag_nr}:{i}"}
                                 for i, k in enumerate(self._hol_karten())], "schluessel")
        self.kartenGeaendert.emit()

    def _hol_kategorien(self) -> list:
        return [{"titel": k, "chips": list(liste)} for k, liste in self.kategorien.items()]

    stand = Property("QVariant", _ansicht, notify=standGeaendert)
    figurenListe = Property("QVariant", _hol_figuren, notify=figurenGeaendert)
    karten = Property("QVariant", _hol_karten, notify=kartenGeaendert)
    kategorienListe = Property("QVariant", _hol_kategorien, notify=kategorienGeaendert)
    optionenListe = Property("QVariant", lambda self: self._optionen, constant=True)
    gespraech = Property(QObject, lambda self: self._chat, constant=True)
    freiGespraech = Property(QObject, lambda self: self._frei_chat, constant=True)
    kartenModell = Property(QObject, lambda self: self._karten_modell, constant=True)

    # -- Grundlagen ----------------------------------------------------------------------
    def senden(self, auftrag: dict) -> None:
        if self.leitung is not None:
            self.leitung.senden(auftrag)

    def _text_setzen(self, feld: str, wert: str) -> None:
        self.texte[feld] = wert
        self.feldNeu.emit(feld, wert)

    def _melden(self, text: str, farbname: str, laeuft: bool) -> None:
        self.laeuft = laeuft
        self.status = (text, farbname)
        self._neu()

    def zeigen(self, seite: str) -> None:
        if seite in ("start", "zentrale"):
            self.im_ablauf = False
        if self.seite == "ansehen" and seite != "ansehen":
            self._entwurf_merken()
        self.seite = seite
        self._neu()

    @Slot(str, str)
    def setzen(self, feld: str, text: str) -> None:
        """Eingabe in QML; Alter und Wünsche wirken sofort auf Schritt-Leiste und Steckbrief."""
        self.texte[feld] = text
        if feld == "idee":
            self.auswahl["idee"] = " ".join(text.split())[:CG.MAX_IDEE]
            self._neu()
        elif feld == "alter":
            self._neu()

    @Slot()
    def zurueck(self) -> None:
        s = self.seite
        if s == "aussehen":
            self.zeigen("person" if self.aussehen_modus == "neu" else "ansehen")
        elif s == "eig":
            self.schritt(1)
        elif s == "vorschlaege":
            self.zeigen({"frei": "frei", "zufall": "start"}.get(self.weg, "eig"))
        elif s == "ansehen":
            self.zeigen(self.zurueck_von_ansehen)
        else:
            self.zeigen({"start": "zentrale", "frei": "start", "person": "start", "namen": "ansehen"}.get(s, "zentrale"))

    @Slot(int)
    def schritt(self, i: int) -> None:
        if i == 0:
            self.zeigen("person")
        elif i == 1:
            self.personWeiter()
        elif i == 2 and self._person_pruefen():
            self.zeigen("eig")
        elif i == 3 and self.vorschlaege:
            self.zeigen("vorschlaege")
        elif i == 4 and self.art == "vorschlag" and self.entwurf:
            self._namen_oeffnen()

    # -- Gespräch mit der KI (schneller Weg) -----------------------------------------------
    @Slot()
    def chatUmschalten(self) -> None:  # noqa: N802 – Name in QML
        self.chat_offen = not self.chat_offen
        self._neu()
        if self.chat_offen:
            self.fokus.emit("chat")

    def _blase(self, modell, text: str, von_ki: bool, zusatz: str = "") -> None:
        modell.einfuegen(modell.anzahl, {"inhalt": text, "ki": von_ki, "zusatz": zusatz})

    def _stand_ki(self) -> dict:
        s = self.auswahl
        return {"geschlecht": s.get("geschlecht") or "", "alter": self._alter_wert() or None,
                "aussehen": dict(s.get("aussehen") or {}), "eigenschaften": list(s.get("eigenschaften") or []),
                "idee": s.get("idee") or ""}

    @Slot()
    def chatSenden(self) -> None:  # noqa: N802
        text = self.texte.get("chat", "").strip()
        if not text:
            return
        self._blase(self._chat, text, False)
        self.editor_nr += 1
        self.senden({"op": "editor", "text": text, "verlauf": self.verlauf[-16:], "stand": self._stand_ki(),
                     "nr": self.editor_nr})
        self.verlauf.append({"wer": "du", "text": text})
        self._text_setzen("chat", "")

    def _ki_antwort(self, ev: dict) -> None:
        if ev.get("nr") not in (None, self.editor_nr):
            return
        antwort = str(ev.get("antwort") or "")
        aend = ev.get("aenderungen") if isinstance(ev.get("aenderungen"), dict) else {}
        felder = list(dict.fromkeys(CF.FELD_TITEL.get(k, k) for k in
                                    [*(k for k in aend if k != "aussehen"), *(aend.get("aussehen") or {})]))
        self._blase(self._chat, antwort, True, ("✏ " + ", ".join(felder)) if felder else "")
        self.verlauf.append({"wer": "ki", "text": antwort})
        if aend:
            self.vor_ki = self._stand_ki()
            self._stand_setzen(CG.stand_anwenden(self._stand_ki(), aend))

    @Slot()
    def kiZurueck(self) -> None:  # noqa: N802
        if self.vor_ki is not None:
            stand, self.vor_ki = self.vor_ki, None
            self._stand_setzen(stand)
            self._melden("↺ Letzte Änderung der KI zurückgenommen.", "dim", False)

    def _stand_setzen(self, stand: dict) -> None:
        """Einen Stand auf alle Seiten übertragen – danach bleibt jedes Feld per Klick frei änderbar."""
        g = stand.get("geschlecht") or ""
        self.auswahl.update(geschlecht=g, aussehen=dict(stand.get("aussehen") or {}),
                            eigenschaften=list(stand.get("eigenschaften") or [])[:self.max_eig],
                            idee=str(stand.get("idee") or ""))
        self._text_setzen("alter", str(stand["alter"]) if stand.get("alter") else "")
        if self.aussehen_modus == "neu":
            self.aussehen_g = g or "n"
            self._aussehen_setzen(self.auswahl["aussehen"])
        self._text_setzen("idee", self.auswahl["idee"])
        self._neu()

    # -- Freier Weg: in eigenen Worten mit der KI -------------------------------------------
    @Slot()
    def freiStarten(self) -> None:  # noqa: N802
        self.weg, self.art, self.entwurf, self.im_ablauf = "frei", "vorschlag", {}, True
        self.zeigen("frei")
        self.fokus.emit("frei_eingabe")

    def _frei_stand(self) -> dict:
        try:
            alter = int(self.texte.get("frei_alter", "").strip())
        except ValueError:
            alter = None
        return {"geschlecht": self.frei_geschlecht, "alter": alter,
                **{k: self.texte.get("frei_" + k, "").strip() for k in CG.STECKBRIEF}}

    def _frei_setzen(self, stand: dict) -> None:
        g = stand.get("geschlecht") or ""
        self.frei_geschlecht = g if g in CG.GESCHLECHTER else ""
        self._text_setzen("frei_alter", str(stand["alter"]) if stand.get("alter") else "")
        for k in CG.STECKBRIEF:
            if self.texte.get("frei_" + k, "") != (stand.get(k) or ""):
                self._text_setzen("frei_" + k, stand.get(k) or "")
        self._neu()

    @Slot(int)
    def freiGeschlecht(self, i: int) -> None:  # noqa: N802
        self.frei_geschlecht = CF.GESCHLECHT_KNOEPFE[i - 1][0] if 1 <= i <= len(CF.GESCHLECHT_KNOEPFE) else ""
        self._neu()

    @Slot()
    def freiSenden(self) -> None:  # noqa: N802
        text = self.texte.get("frei_eingabe", "").strip()
        if not text:
            return
        self._blase(self._frei_chat, text, False)
        self.frei_nr += 1
        self.senden({"op": "frei", "text": text, "verlauf": self.frei_verlauf[-16:], "stand": self._frei_stand(),
                     "nr": self.frei_nr})
        self.frei_verlauf.append({"wer": "du", "text": text})
        self._text_setzen("frei_eingabe", "")

    def _frei_antwort(self, ev: dict) -> None:
        if ev.get("nr") not in (None, self.frei_nr):
            return
        antwort = str(ev.get("antwort") or "")
        aend = ev.get("aenderungen") if isinstance(ev.get("aenderungen"), dict) else {}
        titel = {**{k: v[0].split(" ", 1)[1] for k, v in CG.STECKBRIEF.items()}, "geschlecht": "Geschlecht",
                 "alter": "Alter"}
        geaendert = [titel[k] for k in titel if k in aend]
        self._blase(self._frei_chat, antwort, True, ("✏ " + ", ".join(geaendert)) if geaendert else "")
        self.frei_verlauf.append({"wer": "ki", "text": antwort})
        if aend:
            self.frei_vor = self._frei_stand()
            self._frei_setzen({**self.frei_vor, **aend})

    @Slot()
    def freiZurueck(self) -> None:  # noqa: N802
        if self.frei_vor is not None:
            stand, self.frei_vor = self.frei_vor, None
            self._frei_setzen(stand)
            self._melden("↺ Letzte Änderung der KI zurückgenommen.", "dim", False)

    # -- Übersicht: angelegte Charaktere und die Funktionen für den aktiven --------------------
    def liste_holen(self) -> None:
        self.zuletzt_geholt = time.monotonic()
        self.senden({"op": "liste"})

    def _liste_zeigen(self, ev: dict) -> None:
        self.figuren = [e for e in ev.get("liste") or [] if isinstance(e, dict)]
        self.aktiv = ev.get("aktiv") if isinstance(ev.get("aktiv"), dict) else {}
        self.kopf_name = str(self.aktiv.get("name") or "")
        if self.wird_aktiv and self.aktiv.get("key") == self.wird_aktiv:
            self.wird_aktiv = ""
            self.status = (f"✅ {self.kopf_name} ist aktiv.", "ok")
        self.figurenGeaendert.emit()
        self._neu()

    @Slot(int)
    def figurKlick(self, i: int) -> None:  # noqa: N802
        if i == len(self.figuren):
            self.zeigen("start")
            return
        if i == len(self.figuren) + 1:
            self.senden({"op": "chatten"})
            self._melden("💬 Ein frischer Chat öffnet sich im Terminal …", "dim", False)
            return
        if 0 <= i < len(self.figuren) and not self.figuren[i].get("aktiv"):
            e = self.figuren[i]
            self.senden({"op": "aktion", "was": "aktivieren", "key": e.get("key")})
            self.wird_aktiv = str(e.get("key") or "")
            self._melden(f"🎭 {e.get('name')} wird aktiv …", "dim", False)

    @Slot(str)
    def knopf(self, was: str) -> None:
        a, name = self.aktiv, str(self.aktiv.get("name") or "")
        if not name or not self._knoepfe().get(was, {}).get("an"):
            return
        if was == "aussehen":
            self.senden({"op": "laden", "name": name})
        elif was == "kopie":
            neu = self.fenster.text_fragen("Kopie anlegen", f"Name der Kopie (leer = „{name} Kopie“):")
            if neu is not None:
                self.senden({"op": "kopie", "key": a.get("key"), "name": neu.strip()})
        elif was == "loeschen":
            if self.fenster.ja_nein(f"{name} wirklich löschen? Chats, Bilder und Eigenes werden beiseitegelegt, nicht "
                                    "gelöscht.", "Ja, löschen", "Nein"):
                self.senden({"op": "loeschen", "key": a.get("key")})
        else:
            if was == "sperre":
                was = "kern_entsperren" if a.get("gesperrt") else "kern_sperren"
            self.senden({"op": "aktion", "was": was})
            if was == "bearbeiten":
                self._melden("📝 Im Terminal geht's weiter: Name, Wesen und Ton bearbeiten.", "dim", False)

    # -- Zufall ----------------------------------------------------------------------------
    @Slot(str)
    def zufallWer(self, wer: str) -> None:  # noqa: N802
        self.zufall["wer"] = wer
        self._neu()

    @Slot(int)
    def zufallAnzahl(self, n: int) -> None:  # noqa: N802
        self.zufall["anzahl"] = n
        self._neu()

    @Slot()
    def zufallSenden(self) -> None:  # noqa: N802
        auftrag = {"op": "zufall", **self.zufall, "alter_von": self.texte.get("zufall_von", "").strip(),
                   "alter_bis": self.texte.get("zufall_bis", "").strip(),
                   "wuensche": self.texte.get("wuensche", "").strip()}
        try:
            CG.zufall_pruefen(auftrag["wer"], auftrag["anzahl"], auftrag["alter_von"], auftrag["alter_bis"])
        except ValueError as e:
            self._melden(str(e), "warn", False)
            return
        self.weg, self.im_ablauf, self.art = "zufall", False, "zufall"
        self.senden(auftrag)
        self.vorschlaege = []
        self._karten_neu()
        self.zeigen("vorschlaege")

    # -- Person und Aussehen ---------------------------------------------------------------
    @Slot()
    def erschaffen(self) -> None:
        self.im_ablauf, self.weg = True, "schnell"
        self.art, self.entwurf = "vorschlag", {}
        self.zeigen("person")

    @Slot(str)
    def geschlecht(self, g: str) -> None:
        self.auswahl["geschlecht"] = g
        self.auswahl["aussehen"] = CG.aussehen_pruefen(self.auswahl.get("aussehen"), g)
        self._neu()
        self.fokus.emit("alter")

    def _person_pruefen(self) -> bool:
        if not self.auswahl["geschlecht"]:
            self._melden("Wähl zuerst, wen du suchst: weiblich, männlich oder nichtbinär.", "warn", False)
            return False
        if not self.texte.get("alter", "").strip():
            self._melden("Tipp das Alter als Zahl ein, z. B. 25.", "warn", False)
            return False
        alter = self._alter_wert()
        if alter < self.alter_min:
            self._melden(f"Charaktere sind immer erwachsen – mindestens {self.alter_min} Jahre.", "warn", False)
            return False
        self.auswahl["alter"] = min(alter, self.alter_max)
        if str(self.auswahl["alter"]) != self.texte.get("alter", "").strip():
            self._text_setzen("alter", str(self.auswahl["alter"]))
        self._melden("", "dim", False)
        return True

    @Slot()
    def personWeiter(self) -> None:  # noqa: N802
        if self._person_pruefen():
            self._aussehen_oeffnen(self.auswahl["geschlecht"], self.auswahl.get("aussehen") or {}, "neu")

    def _aussehen_oeffnen(self, g: str, aussehen: dict, modus: str) -> None:
        self.aussehen_modus, self.aussehen_g = modus, g
        self._aussehen_setzen(aussehen)
        self.zeigen("aussehen")

    def _aussehen_setzen(self, a: dict) -> None:
        self.wahlwerte = {f: str(a.get(f) or "") if a.get(f) in CG.AUSWAHL_FELDER[f] else "" for f in WAHL_FELDER}
        self.farbwerte = {f: str(a.get(f) or "").lower() for f in FARBEN}
        self.form_fest = str(a.get("koerperform") or "") if a.get("koerperform_fest") else ""
        self._form_auffrischen()

    def _aussehen_roh(self) -> dict:
        a = dict(self.wahlwerte)
        a.update(self.farbwerte)
        if self.form_fest:
            a.update(koerperform=self.form_fest, koerperform_fest=True)
        return a

    def _form_auffrischen(self) -> None:
        if self.aussehen_modus == "neu":             # Klicks gelten sofort, auch für Steckbrief und Gespräch
            self.auswahl["aussehen"] = CG.aussehen_pruefen(self._aussehen_roh(), self.aussehen_g)
        self._neu()

    @Slot(str, int)
    def wahl(self, feld: str, i: int) -> None:
        if feld in self.wahlwerte:
            werte = ["", *CG.AUSWAHL_FELDER[feld]]
            self.wahlwerte[feld] = werte[i] if 0 <= i < len(werte) else ""
            self._form_auffrischen()

    @Slot(str, str)
    def tupfer(self, feld: str, hexwert: str) -> None:
        """Farbtupfer wählen; noch einmal auf den gewählten = egal."""
        if feld in self.farbwerte:
            h = hexwert.lower()
            self.farbwerte[feld] = "" if self.farbwerte[feld] == h else h
            self._form_auffrischen()

    @Slot(str)
    def eigeneFarbe(self, feld: str) -> None:  # noqa: N802
        if feld in self.farbwerte:
            h = self.fenster.farbe_fragen(self.farbwerte[feld] or "#888888")
            if h:
                self.farbwerte[feld] = h.lower()
                self._form_auffrischen()

    @Slot(str)
    def form(self, name: str) -> None:
        self.form_fest = "" if self.form_fest == name else name
        self._form_auffrischen()

    @Slot()
    def aussehenWeiter(self) -> None:  # noqa: N802
        a = CG.aussehen_pruefen(self._aussehen_roh(), self.aussehen_g)
        if self.aussehen_modus == "neu":
            self.auswahl["aussehen"] = a
            self.zeigen("eig")
            return
        self._text_setzen("f_kern", CG.kern_neu(self.texte.get("f_kern", ""), self.entwurf.get("aussehen") or {}, a))
        self.entwurf["aussehen"] = {**a, "geschlecht": self.aussehen_g} if self.art == "bestehend" else a
        self.aussehen_geaendert = True
        self.zeigen("ansehen")
        self._melden("👗 Aussehen geändert – 🎨 malt das Porträt neu.", "ok", False)

    @Slot()
    def aussehenAendern(self) -> None:  # noqa: N802
        g = self.entwurf.get("geschlecht") if self.entwurf.get("geschlecht") in CG.GESCHLECHTER else "n"
        self.entwurf["kern"] = self.texte.get("f_kern", "")
        self._aussehen_oeffnen(g, self.entwurf.get("aussehen") or {}, "aendern")

    # -- Wesen und Varianten ---------------------------------------------------------------
    @Slot(str)
    def chip(self, eigenschaft: str) -> None:
        gewaehlt = self.auswahl["eigenschaften"]
        if eigenschaft in gewaehlt:
            gewaehlt.remove(eigenschaft)
        elif len(gewaehlt) < self.max_eig:
            gewaehlt.append(eigenschaft)
        self._neu()

    @Slot()
    def vorschlaegeHolen(self) -> None:  # noqa: N802
        if self.weg == "zufall":
            self.zufallSenden()
            return
        if self.weg == "frei":
            stand = self._frei_stand()
            self.senden({"op": "vorschlaege", "geschlecht": stand["geschlecht"], "alter": stand["alter"],
                         "frei": {k: stand[k] for k in CG.STECKBRIEF}})
        elif not self.auswahl["eigenschaften"]:
            return
        else:
            self.senden({"op": "vorschlaege", **self.auswahl, "alter": self._alter_wert() or self.auswahl["alter"]})
        self.vorschlaege = []
        self._karten_neu()
        self.zeigen("vorschlaege")

    @Slot(int)
    def vorschlagAnsehen(self, i: int) -> None:  # noqa: N802
        if 0 <= i < len(self.vorschlaege):
            self._entwurf_merken()                # ein Ergebnis kann nach dem Zurückgehen gekommen sein
            v = self.vorschlaege[i]
            self.ansehen({k: w for k, w in v.items() if k != "bild"}, str(v.get("bild") or ""), "vorschlaege")

    # -- Ansehen, Name, Übernehmen ---------------------------------------------------------
    def _neue_kennung(self) -> int:
        self.kennung += 1
        return self.kennung

    def _variante(self, kennung) -> dict | None:
        return next((v for v in self.vorschlaege if kennung is not None and v.get("kennung") == kennung), None)

    def _entwurf_merken(self) -> None:
        """Geändertes des offenen Entwurfs in seine Variante zurückschreiben – sonst ginge es beim Zurück verloren."""
        v = self._variante(self.entwurf.get("kennung"))
        if v is not None:
            v.update(self._felder(), bild=self.bild or v.get("bild") or "")
            self._karten_neu()

    def _ergebnis(self, ev: dict) -> None:
        """Verbessertes Feld oder neues Porträt: gehört dem Entwurf, für den es bestellt wurde (`nr`)."""
        bild, nr = ev.get("t") == "bild", ev.get("nr")
        feld, text = str(ev.get("feld") or ""), str(ev.get("text") or "")
        pfad, seed = str(ev.get("pfad") or ""), ev.get("seed")
        gueltig = bool(text) and feld in {f for f, *_ in ANSEHEN_FELDER}
        if nr in (None, self.entwurf.get("kennung")):
            if bild:
                self.bild = pfad
                self.bild_nr += 1
                self.entwurf["seed"] = seed
                self._text_setzen("seed", str(seed or ""))
                self._neu()
                return
            if gueltig:
                self._text_setzen("f_" + feld, text)
            self.funken_aus.discard(feld)
            self._melden("✨ verbessert – gefällt es dir? Sonst noch einmal ✨ oder selbst ändern.", "ok", False)
            return
        was, v = "Das neue Bild" if bild else "Die Verbesserung", self._variante(nr)
        if v is None:
            self._melden(f"{was} gehört zu einem Entwurf, der nicht mehr offen ist – hier nicht eingesetzt.", "warn",
                         False)
            return
        if bild:
            v.update(bild=pfad, seed=seed)
        elif gueltig:
            v[feld] = text
        self._karten_neu()
        self._melden(f"{was} gehört zu „{v.get('name')}“ und steht dort bei den Varianten.", "ok", False)

    def ansehen(self, entwurf: dict, bild: str, zurueck: str) -> None:
        self._entwurf_merken()
        self.entwurf, self.bild = dict(entwurf), bild
        self.entwurf.setdefault("kennung", self._neue_kennung())
        self.bild_nr += 1
        self.zurueck_von_ansehen = zurueck
        self.art = "bestehend" if entwurf.get("bestehend") else "zufall" if entwurf.get("zufall") else "vorschlag"
        self.im_ablauf = self.art == "vorschlag"
        self.aussehen_geaendert = False
        self.namen_bisher = []
        for feld, *_ in ANSEHEN_FELDER:
            self._text_setzen("f_" + feld, str(entwurf.get(feld) or ""))
        self._text_setzen("seed", str(entwurf.get("seed") or ""))
        self.sichtbar = SICHTBAR[self.art]
        self.aussehen_k_an = self.art != "zufall" and not entwurf.get("frei")    # frei: im Steckbrief ändern
        self.funken_aus.clear()
        self.zeigen("ansehen")

    def _felder(self) -> dict:
        d = dict(self.entwurf)
        for feld, *_ in ANSEHEN_FELDER:
            d[feld] = self.texte.get("f_" + feld, "").strip()
        d["seed"] = self.texte.get("seed", "").strip()          # leer: der bisherige bzw. ein neuer Seed
        return d

    @Slot(str)
    def verbessern(self, feld: str) -> None:
        self.funken_aus.add(feld)
        self.senden({"op": "verbessern", "feld": feld, "entwurf": self._felder(),
                     "wunsch": self.texte.get("wunsch", "").strip(), "nr": self.entwurf.get("kennung")})
        self._melden(f"✨ Die KI verbessert „{feld}“ …", "dim", True)

    @Slot(bool)
    def neuMalen(self, neues_gesicht: bool) -> None:  # noqa: N802
        self.senden({"op": "neu_malen", "entwurf": self._felder(), "neues_gesicht": neues_gesicht,
                     "nr": self.entwurf.get("kennung")})

    @Slot()
    def seedWuerfeln(self) -> None:  # noqa: N802
        self._text_setzen("seed", str(CG.neuer_seed()))

    @Slot()
    def fertig(self) -> None:
        d = self._felder()
        if self.art == "vorschlag":
            self._namen_oeffnen()
            return
        if self.art == "bestehend":
            self.senden({"op": "speichern", "name": self.entwurf.get("name") or "", "kern": d.get("kern"),
                         "stil": d.get("stil"), "seed": d.get("seed"), "bild": self.bild,
                         "aussehen": d.get("aussehen") if self.aussehen_geaendert else None})
        else:
            self.senden({"op": "uebernehmen", "entwurf": d, "bild": self.bild})
        self._melden("💾 wird gespeichert …", "dim", True)

    def _namen_oeffnen(self) -> None:
        self.zeigen("namen")
        if not self.namen_bisher:                # neuer Entwurf: Name der Karte vorbelegen, Namen holen
            self._text_setzen("eigener_name", str(self.entwurf.get("name") or ""))
            self.namenHolen()

    @Slot()
    def namenHolen(self) -> None:  # noqa: N802
        self.namen_nr += 1
        self._namen_zeigen([])
        self.senden({"op": "namen", "entwurf": self._felder(), "bisher": list(self.namen_bisher), "nr": self.namen_nr})

    def _namen_zeigen(self, liste: list[dict]) -> None:
        self.namen = liste[:CG.ANZAHL_NAMEN]
        self.name_wahl = -1
        self._neu()

    @Slot(int)
    def nameWahl(self, i: int) -> None:  # noqa: N802
        if 0 <= i < len(self.namen):
            self._text_setzen("eigener_name", str(self.namen[i]["name"]))
            self.name_wahl = i
            self._neu()

    @Slot()
    def namenFertig(self) -> None:  # noqa: N802
        name = CG.name_sauber(self.texte.get("eigener_name", ""))
        if not name:
            self._melden("Wähl einen Namen oder tipp einen eigenen ein.", "warn", False)
            return
        self.senden({"op": "uebernehmen", "entwurf": {**self._felder(), "name": name}, "bild": self.bild})
        self._melden("💾 wird gespeichert …", "dim", True)

    # -- Ereignisse der Sitzung ------------------------------------------------------------
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "start":
            self.kategorien = ev.get("kategorien") or {}
            self.max_eig = int(ev.get("max_eigenschaften") or CG.MAX_EIGENSCHAFTEN)
            self.alter_min = int(ev.get("alter_min") or CG.ALTER_MIN)
            self.alter_max = int(ev.get("alter_max") or CG.ALTER_MAX)
            if ev.get("aktiv"):
                self.kopf_name = str(ev["aktiv"])
            self.kategorienGeaendert.emit()
            self._neu()
        elif t == "liste":
            self._liste_zeigen(ev)
        elif t == "vorschlaege":
            self.vorschlag_nr = int(ev.get("nr") or 0)
            self.vorschlaege = [{**v, "bild": "", "kennung": self._neue_kennung()}
                                for v in ev.get("liste") or [] if isinstance(v, dict)]
            self._karten_neu()
            self._neu()
        elif t == "vorschlag_bild":
            i = int(ev.get("index", -1))
            if int(ev.get("nr") or 0) == self.vorschlag_nr and 0 <= i < len(self.vorschlaege):
                v, pfad = self.vorschlaege[i], str(ev.get("pfad") or "")
                if v["kennung"] == self.entwurf.get("kennung"):       # schon geöffnet: ein neu gemaltes Bild bleibt
                    self.bild = self.bild or pfad
                    pfad = self.bild
                    self._neu()
                v["bild"] = pfad
                self._karten_neu()
        elif t in ("verbessert", "bild"):
            self._ergebnis(ev)
        elif t == "editor":
            self._ki_antwort(ev)
        elif t == "frei":
            self._frei_antwort(ev)
        elif t == "namen":
            if ev.get("nr") in (None, self.namen_nr):
                liste = [n for n in ev.get("liste") or [] if isinstance(n, dict) and n.get("name")]
                self.namen_bisher += [n["name"] for n in liste]
                self._namen_zeigen(liste)
        elif t == "uebernommen":
            self.zeigen("zentrale")
            self._melden(f"🎭 {ev.get('name')} ist angelegt und jetzt aktiv – Profil, Charakter-Datei und "
                         "Profilbild sind gespeichert.", "ok", False)
            self.liste_holen()
        elif t == "bearbeiten":
            daten = ev.get("daten")
            if not daten:
                self._melden(f"{ev.get('name')} hat noch keine Charakter-Datei – erschaffe einen Charakter "
                             "(✨ Eigene erschaffen) oder lass die KI im Chat eine anlegen.", "warn", False)
                return
            self.ansehen({**daten, "bestehend": True, "name": ev.get("name") or daten.get("name")},
                         str(ev.get("bild") or ""), "zentrale")
            self._melden(f"✏ Du bearbeitest {ev.get('name')}. Seed eintippen → 🎨 Vorschau → 💾 Speichern.", "dim",
                         False)
        elif t == "gespeichert":
            self._melden(f"💾 Charakter von {ev.get('name')} gespeichert (alter Stand im Papierkorb).", "ok", False)
            self.liste_holen()
        elif t == "status":
            self._melden(str(ev.get("text") or ""), "dim", bool(ev.get("laeuft")))
        elif t == "chat_laeuft":                     # weiter geht es im Terminal: Platz machen
            self._melden("💬 Weiter geht es im Terminal.", "ok", False)
            self.fenster.showMinimized()
        elif t == "fehler":
            self.funken_aus.clear()
            self.wird_aktiv = ""
            self._melden("⚠ " + str(ev.get("text") or ""), "fehler", False)
        elif t == "vorne":
            if self.fenster is not None:
                self.fenster.nach_vorn()
            self.liste_holen()

    def getrennt(self) -> None:
        self._melden("Verbindung zur Sitzung getrennt – /charakter neu öffnen.", "fehler", False)


class CharakterQuickFenster(QWidget):
    """Hülle um die QML-Fläche: Rückfragen als Dialoge, beim Zurückkommen die Übersicht auffrischen."""

    bruecke: Bruecke

    def changeEvent(self, ev):  # noqa: N802
        super().changeEvent(ev)
        b = getattr(self, "bruecke", None)
        if (b is not None and ev.type() == QEvent.Type.ActivationChange and self.isActiveWindow()
                and b.seite == "zentrale" and time.monotonic() - b.zuletzt_geholt > 2):
            b.liste_holen()

    def nach_vorn(self) -> None:
        import fensterlage
        fensterlage.nach_vorne(self)

    def text_fragen(self, titel: str, text: str) -> str | None:
        wert, ok = QInputDialog.getText(self, titel, text)
        return wert if ok else None

    def ja_nein(self, frage: str, ja: str, nein: str) -> bool:
        from kern_fenster import ja_nein
        return ja_nein(self, frage, ja, nein)

    def farbe_fragen(self, alt: str) -> str:
        c = QColorDialog.getColor(QColor(alt), self, "Eigene Farbe")
        return c.name() if c.isValid() else ""


def bauen(leitung=None):
    """Brücke vor dem Laden der QML-Datei anlegen (QML greift beim Aufbau schon auf `charakter` zu)."""
    bruecke = Bruecke()
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"charakter": bruecke}, TITEL,
                                           (1220, 940), klasse=CharakterQuickFenster)
    bruecke.fenster = fenster
    fenster.bruecke = bruecke
    if leitung is not None and not warnungen:
        bruecke.leitung = leitung
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.getrennt.connect(bruecke.getrennt)
        bruecke.senden({"op": "start"})
        bruecke.liste_holen()
    return fenster, warnungen


def starten() -> int:
    from gui_fenster import leitung_oeffnen
    halter: dict = {}

    def vorher() -> bool:
        halter["leitung"] = leitung_oeffnen("/charakter")
        return halter["leitung"] is not None

    return quickbasis.starten("NemiCLI.Charaktere", lambda: bauen(halter["leitung"]),
                              lambda: CF.CharakterFenster(halter["leitung"]), "charakter_fenster_alt", vorher)
