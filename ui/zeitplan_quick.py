"""zeitplan_quick.py – Zeitplan-Aufträge (/zeitplan, `--zeitplan`) in Qt Quick; Aussehen in
ui/qml/ZeitplanFenster.qml.

Gleiche Arbeitsweise wie zeitplan_fenster.py: links ein Monatskalender (Tage mit Läufen leuchten, ein Klick zeigt,
was an dem Tag startet) und die Aufträge, rechts der Auftrag selbst. Mit `--vorschlag <datei>` öffnet ein Vorschlag
der KI – gespeichert oder gelöscht wird erst mit dem Klick des Nutzers. Eingetragen wird über tools/zeitplan.py
(Windows-Aufgabenplanung). Rückfall auf das bisherige Fenster: Config `zeitplan_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import os
import sys
from datetime import date, timedelta

import quickbasis
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from zeitplan_fenster import ARTEN, TAGE

import zeitplan as Z

QML_DATEI = "ZeitplanFenster.qml"
TITEL = "NemiCLI – Zeitplan"
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember")


class Bruecke(QObject):
    geaendert = Signal()
    felderNeu = Signal(str, str)                 # Name, Auftrag
    zeitNeu = Signal(int, int)
    fertig = Signal()

    def __init__(self, frage=None, heute: date | None = None):
        super().__init__()
        self.frage = frage or (lambda _text: True)
        self.heute = heute or date.today()
        self.auftraege: dict[str, dict] = {}
        self.windows: dict[str, dict] = {}
        self.geladen = ""                        # Name des Auftrags im Editor („“ = neu)
        self.art = "taeglich"
        self.zeit = "09:00"
        self.tage: set[int] = set()
        self.datum = self.heute + timedelta(days=1)
        self.abstand = 2
        self.in_stunden = True
        self.monat = (self.heute.year, self.heute.month)
        self.tag = self.heute
        self._status = ("", "dim")
        self._banner = ""
        self._bericht = None

    # -- Stand für QML -----------------------------------------------------------------
    def _stand(self) -> dict:
        vorschau, vfarbe = self.vorschau()
        return {
            "liste": [{"name": n, "zeile": self._zeile(n)} for n in sorted(self.auftraege, key=str.lower)],
            "geladen": self.geladen, "art": self.art,
            "arten": [{"schluessel": s, "text": t, "symbol": z} for s, t, z in ARTEN],
            "tage_namen": list(TAGE), "tage": [i in self.tage for i in range(7)],
            "datum": f"{self.datum:%d.%m.%Y}", "abstand": self.abstand, "in_stunden": self.in_stunden,
            "vorschau": vorschau, "vorschau_farbe": vfarbe, **self._stand_texte(),
            "status": self._status[0], "status_farbe": self._status[1], "banner": self._banner,
            "loeschen_an": bool(self.geladen), "monat": self._monat_ansicht(), "tag_text": self._tag_text()}

    stand = Property("QVariant", _stand, notify=geaendert)

    def _zeile(self, n: str) -> str:
        w = self.windows.get(n)
        zusatz = f"\nnächster Lauf: {w['naechster']}" if w and w.get("naechster") else ""
        return f"{self.auftraege[n].get('wann_text', '')}{zusatz}"

    def _laeuft(self, d: date) -> list[tuple[str, str]]:
        return sorted((zeit, n) for n, a in self.auftraege.items() for zeit in Z.laeuft_am(a["wann"], d))

    def _monat_ansicht(self) -> dict:
        jahr, monat = self.monat
        erster = date(jahr, monat, 1)
        start = erster - timedelta(days=erster.weekday())
        zellen = []
        for i in range(42):
            d = start + timedelta(days=i)
            zellen.append({"tag": d.day, "iso": d.isoformat(), "im_monat": d.month == monat,
                           "markiert": d.month == monat and bool(self._laeuft(d)), "heute": d == self.heute,
                           "gewaehlt": d == self.tag})
        return {"titel": f"{MONATE[monat - 1]} {jahr}", "zellen": zellen}

    def _tag_text(self) -> str:
        eintraege = self._laeuft(self.tag)
        kopf = f"{TAGE[self.tag.weekday()]}, {self.tag:%d.%m.%Y}"
        if not eintraege:
            return f"{kopf}: nichts geplant."
        return kopf + ":\n" + "\n".join(f"  • {'laufend' if zeit == 'laufend' else zeit + ' Uhr'}  {n}"
                                         for zeit, n in eintraege)

    def eingabe(self) -> str:
        """Die Zeitangabe so, wie parse_wann sie versteht."""
        if self.art == "taeglich":
            return f"täglich {self.zeit}"
        if self.art == "woechentlich":
            tage = [Z._KURZTAG[Z.WOCHE[i]] for i in sorted(self.tage)]
            return f"wöchentlich {','.join(tage)} {self.zeit}" if tage else "wöchentlich"
        if self.art == "intervall":
            return f"alle {self.abstand} {'stunden' if self.in_stunden else 'minuten'}"
        if self.art == "einmal":
            return f"einmal {self.datum.isoformat()} {self.zeit}"
        return "anmeldung"

    def vorschau(self) -> tuple[str, str]:
        try:
            return "🕒 " + Z.wann_text(Z.parse_wann(self.eingabe())), "text"
        except ValueError as e:
            return "⚠ " + str(e).split("\n")[0], "warn"

    def _stand_texte(self) -> dict:
        n = self.geladen
        w = self.windows.get(n) if n else None
        if not n:
            stand = "Neuer Auftrag – erst mit „Speichern“ trägt Windows ihn ein."
        elif w:
            stand = (f"Windows: {w.get('status') or '?'}  ·  letzter Lauf: {w.get('letzter') or '–'}  ·  "
                     f"nächster: {w.get('naechster') or '–'}")
        else:
            stand = "In Windows (noch) nicht eingetragen – „Speichern“ trägt ihn neu ein."
        b = Z.letzter_bericht(n) if n else None
        self._bericht = b
        return {"stand_text": stand, "bericht_da": b is not None,
                "bericht": f"Letzter Bericht: {b.name} – {Z.bericht_kopfzeile(b)}" if b else
                           ("Noch kein Bericht." if n else "")}

    # -- Daten -------------------------------------------------------------------------
    def laden(self) -> None:
        self.auftraege = {a["name"]: a for a in Z.alle_auftraege() if isinstance(a.get("wann"), dict)}
        self.geaendert.emit()

    def windows_stand(self) -> None:
        try:
            self.windows = Z._windows_liste()
        except Exception:
            self.windows = {}
        self.geaendert.emit()

    def _melden(self, text: str, farbname: str) -> None:
        self._status = (text, farbname)
        self.geaendert.emit()

    def _wann_setzen(self, w: dict) -> None:
        if "zeit" in w:
            self.zeit = str(w["zeit"])
        self.tage = {i for i in range(7) if Z.WOCHE[i] in w.get("tage", [])}
        if w.get("art") == "intervall":
            minuten = int(w.get("minuten", 120))
            self.in_stunden = minuten % 60 == 0
            self.abstand = minuten // 60 if self.in_stunden else minuten
        if w.get("art") == "einmal" and w.get("datum"):
            self.datum = date.fromisoformat(str(w["datum"]))
        self.art = str(w.get("art", "taeglich"))
        self.zeitNeu.emit(int(self.zeit[:2]), int(self.zeit[3:5]))

    # -- Klicks ------------------------------------------------------------------------
    @Slot()
    def neu(self) -> None:
        self.geladen = ""
        self.felderNeu.emit("", "")
        self._wann_setzen({"art": "taeglich", "zeit": "09:00"})
        self._melden("", "dim")

    @Slot(str)
    def waehlen(self, n: str) -> None:
        a = self.auftraege.get(n)
        if not a:
            return
        self.geladen = n
        self.felderNeu.emit(n, a.get("auftrag", ""))
        self._wann_setzen(a["wann"])
        self._melden("", "dim")

    @Slot(str)
    def artSetzen(self, art: str) -> None:  # noqa: N802 – Name in QML
        self.art = art
        self.geaendert.emit()

    @Slot(int)
    def tagUmschalten(self, i: int) -> None:  # noqa: N802
        self.tage ^= {i}
        self.geaendert.emit()

    @Slot(int, int)
    def zeitSetzen(self, h: int, m: int) -> None:  # noqa: N802
        neu = f"{max(0, min(23, h)):02d}:{max(0, min(59, m)):02d}"
        if neu != self.zeit:
            self.zeit = neu
            self.geaendert.emit()

    @Slot(int)
    def abstandSetzen(self, n: int) -> None:  # noqa: N802
        self.abstand = max(1, min(999, n))
        self.geaendert.emit()

    @Slot()
    def stundenUmschalten(self) -> None:  # noqa: N802
        self.in_stunden = not self.in_stunden
        self.geaendert.emit()

    @Slot(int)
    def monatWechseln(self, schritt: int) -> None:  # noqa: N802
        jahr, monat = self.monat
        monat += schritt
        jahr, monat = jahr + (monat - 1) // 12, (monat - 1) % 12 + 1
        self.monat = (jahr, monat)
        self.geaendert.emit()

    @Slot(str)
    def tagKlick(self, iso: str) -> None:  # noqa: N802
        d = date.fromisoformat(iso)
        self.tag = d
        if (d.year, d.month) != self.monat:
            self.monat = (d.year, d.month)
        if self.art == "einmal" and d >= self.heute:
            self.datum = d                       # Klick im Kalender wählt den Tag für „Einmal“
        self.geaendert.emit()

    @Slot(str, str)
    def speichern(self, name_roh: str, auftrag: str) -> None:
        name = Z.sauberer_name(name_roh)
        if not name:
            self._melden("⚠ Der Name darf nur Buchstaben, Ziffern, Leerzeichen, - und _ enthalten.", "fehler")
            return
        if name != self.geladen and name in self.auftraege and not self.frage(
                f"Es gibt schon einen Auftrag „{name}“. Ersetzen?"):
            return
        try:
            text = Z.anlegen(name, self.eingabe(), auftrag)
            if self.geladen and self.geladen != name:      # umbenannt: den alten Eintrag entfernen
                Z.loeschen(self.geladen)
        except (ValueError, OSError) as e:
            self._melden(f"⚠ Nicht gespeichert: {str(e).splitlines()[0]}", "fehler")
            return
        self._banner = ""
        self.geladen = name
        self.laden()
        self.felderNeu.emit(name, auftrag)
        self._melden("✅ " + text.split(" Der Bericht")[0], "ok")
        QTimer.singleShot(50, self.windows_stand)

    @Slot()
    def loeschen(self) -> None:
        n = self.geladen
        if not n or not self.frage(f"Auftrag „{n}“ wirklich löschen?"):
            return
        try:
            text = Z.loeschen(n)
        except (ValueError, OSError) as e:
            self._melden(f"⚠ Nicht gelöscht: {e}", "fehler")
            return
        self._banner = ""
        self.laden()
        self.neu()
        self._melden("🗑 " + text, "ok")

    @Slot()
    def berichtOeffnen(self) -> None:  # noqa: N802
        if self._bericht is not None and self._bericht.is_file():
            os.startfile(str(self._bericht))           # der Nutzer klickt: Standardprogramm für .md

    @Slot()
    def schliessen(self) -> None:
        self.fertig.emit()

    # -- Vorschlag der KI --------------------------------------------------------------
    def vorschlag(self, d: dict) -> None:
        wer = d.get("wer") or "Die KI"
        if d["aktion"] == "loeschen":
            self.waehlen(d["name"])
            self._banner = (f"💡 {wer} schlägt vor, „{d['name']}“ zu löschen. Wenn du das willst, klick auf "
                            "„Löschen“ – sonst einfach schließen.")
        else:
            if d["name"] in self.auftraege:
                self.waehlen(d["name"])
            else:
                self.neu()
            self.felderNeu.emit(d["name"], d["auftrag"])
            self._wann_setzen(d["wann"])
            self._banner = (f"💡 Vorschlag von {wer}. Schau ihn dir an, ändere, was du willst, und klick auf "
                            "„Speichern“. Ohne deinen Klick wird nichts eingetragen.")
        self.geaendert.emit()


def fenster_bauen(vorschlag: dict | None = None):
    from PySide6.QtWidgets import QMessageBox
    bruecke = Bruecke()
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"zeitplan": bruecke}, TITEL,
                                           (1140, 760), (980, 680))
    fenster.bruecke = bruecke
    bruecke.frage = lambda text: QMessageBox.question(fenster, "Zeitplan", text) == QMessageBox.StandardButton.Yes
    bruecke.fertig.connect(fenster.close)
    if not warnungen:
        bruecke.laden()
        bruecke.neu()
        if vorschlag:
            bruecke.vorschlag(vorschlag)
        QTimer.singleShot(50, bruecke.windows_stand)
    return fenster, warnungen


def starten() -> int:
    import zeitplan_fenster
    vorschlag = None
    if "--vorschlag" in sys.argv:
        i = sys.argv.index("--vorschlag")
        if i + 1 < len(sys.argv):
            vorschlag = Z.vorschlag_lesen(sys.argv[i + 1])
    return quickbasis.starten("NemiCLI.Zeitplan", lambda: fenster_bauen(vorschlag),
                              lambda: zeitplan_fenster.ZeitplanFenster(vorschlag), "zeitplan_fenster_alt")

