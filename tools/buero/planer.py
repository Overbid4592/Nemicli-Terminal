"""planer.py – 📅 Planer in Nemi Office: Termine (mit Wiederholung und Erinnerung) und Aufgaben.

Eine SQLite-Datei je Office-Ordner (Planer.nemiplan). Zeiten sind lokale Zeit als Text: "JJJJ-MM-TTTHH:MM",
ganztägige Termine nur "JJJJ-MM-TT". Erinnerungen sieht nach, wer gerade läuft (Sitzung oder Office-Fenster);
`erinnert` merkt sich das zuletzt gemeldete Vorkommen, damit keine Erinnerung doppelt kommt.
"""
from __future__ import annotations

import calendar
import datetime as _dt
import re
import time
from dataclasses import dataclass
from pathlib import Path

from buero.datenbank import WertFehler, datum_iso
from buero.sqlablage import SqlDatei

DATEI = "Planer.nemiplan"
WIEDERHOLUNG = {"": "keine", "taeglich": "täglich", "woechentlich": "wöchentlich", "monatlich": "monatlich",
                "jaehrlich": "jährlich"}
ERINNERUNG = {-1: "keine", 0: "zur Startzeit", 5: "5 Minuten vorher", 15: "15 Minuten vorher",
              30: "30 Minuten vorher", 60: "1 Stunde vorher", 120: "2 Stunden vorher", 1440: "1 Tag vorher"}
WICHTIG = {0: "normal", 1: "wichtig", 2: "sehr wichtig"}
MAX_TITEL = 200
MAX_NOTIZ = 5_000
MAX_EINTRAEGE = 50_000
MAX_ERINNERN_MIN = 7 * 1440
VERPASST_S = 3600              # so lange nach dem Start wird eine verpasste Erinnerung noch gemeldet
_ZEIT = re.compile(r"^\s*(\d{1,2})[:.](\d{2})\s*(?:uhr)?\s*$", re.IGNORECASE)


@dataclass
class Vorkommen:
    """Ein Termin an einem bestimmten Tag (bei Wiederholung eins von vielen)."""
    termin: dict
    start: _dt.datetime
    ende: _dt.datetime
    ganztags: bool

    @property
    def id(self) -> int:
        return self.termin["id"]

    def zeit_text(self) -> str:
        if self.ganztags:
            return "ganztags"
        if self.ende > self.start:
            return f"{self.start:%H:%M}–{self.ende:%H:%M}"
        return f"{self.start:%H:%M}"


def zeit_sauber(roh) -> str | None:
    """"9:30", "09.30 Uhr" -> "09:30"; None = keine Uhrzeit."""
    m = _ZEIT.match(str(roh or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None


def _zeitpunkt(text: str) -> tuple[_dt.datetime, bool]:
    """Gespeicherter Text -> (datetime, ganztags)."""
    if "T" in text:
        return _dt.datetime.fromisoformat(text), False
    return _dt.datetime.combine(_dt.date.fromisoformat(text), _dt.time()), True


def _monat_plus(d: _dt.date, n: int) -> _dt.date:
    """Gleicher Tag n Monate später; fehlt er in dem Monat (31. im April), der letzte Tag. Eine Rate fällt so nie aus."""
    m = d.month - 1 + n
    j, m = d.year + m // 12, m % 12 + 1
    return _dt.date(j, m, min(d.day, calendar.monthrange(j, m)[1]))


def _tage(start: _dt.date, regel: str, von: _dt.date, bis: _dt.date):
    """Tage, an denen ein Termin mit dieser Wiederholung zwischen von und bis (einschließlich) liegt."""
    if not regel:
        if von <= start <= bis:
            yield start
        return
    if start > bis:
        return
    if regel == "taeglich":
        d = max(start, von)
        while d <= bis:
            yield d
            d += _dt.timedelta(days=1)
    elif regel == "woechentlich":
        versatz = (max(start, von) - start).days
        d = start + _dt.timedelta(days=-(-versatz // 7) * 7)
        while d <= bis:
            yield d
            d += _dt.timedelta(days=7)
    elif regel == "monatlich":
        n = max(0, (von.year - start.year) * 12 + von.month - start.month - 1)
        while True:
            d = _monat_plus(start, n)
            n += 1
            if d > bis:
                return
            if d >= von:
                yield d
    elif regel == "jaehrlich":
        for j in range(max(start.year, von.year), bis.year + 1):
            d = _monat_plus(start, (j - start.year) * 12)
            if von <= d <= bis:
                yield d


class Planer(SqlDatei):
    ART = "planer"
    TABELLEN = {
        "termine": "titel TEXT NOT NULL DEFAULT '', beginn TEXT NOT NULL, ende TEXT NOT NULL DEFAULT '', "
                   "ort TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '', erinnern INTEGER NOT NULL DEFAULT -1, "
                   "wiederholung TEXT NOT NULL DEFAULT '', erinnert TEXT NOT NULL DEFAULT ''",
        "aufgaben": "titel TEXT NOT NULL DEFAULT '', faellig TEXT NOT NULL DEFAULT '', wichtig INTEGER NOT NULL "
                    "DEFAULT 0, erledigt INTEGER NOT NULL DEFAULT 0, notiz TEXT NOT NULL DEFAULT '', "
                    "erstellt REAL NOT NULL DEFAULT 0, erledigt_am REAL NOT NULL DEFAULT 0",
    }
    BLEIBT = {"termine": ("erinnert",)}

    @classmethod
    def im_ordner(cls, ordner: str | Path, anlegen: bool = True) -> "Planer | None":
        p = Path(ordner) / DATEI
        if p.is_file():
            return cls.oeffnen(p)
        return cls.anlegen(p) if anlegen else None

    # -- Termine ---------------------------------------------------------------------------
    def _termin_felder(self, felder: dict, alt: dict | None = None) -> dict:
        """Eingabe (titel, datum, von, bis, ort, notiz, wiederholung, erinnern) -> Spalten. WertFehler bei Unsinn."""
        raus: dict = {}
        if "titel" in felder or alt is None:
            t = re.sub(r"\s+", " ", str(felder.get("titel") or "")).strip()
            if not t:
                raise WertFehler("Der Termin braucht einen Titel")
            raus["titel"] = t[:MAX_TITEL]
        alt_start, alt_ganz = _zeitpunkt(alt["beginn"]) if alt else (None, True)
        alt_ende = _zeitpunkt(alt["ende"])[0] if alt and alt.get("ende") else None
        if "datum" in felder:
            d = datum_iso(felder.get("datum"))
            if d is None:
                raise WertFehler(f"„{felder.get('datum')}“ ist kein Datum (TT.MM.JJJJ)")
            tag = _dt.date.fromisoformat(d)
        elif alt_start is not None:
            tag = alt_start.date()
        else:
            raise WertFehler("Das Datum fehlt")
        zeit_neu = "von" in felder or "bis" in felder or "datum" in felder or alt is None
        if zeit_neu:
            von_roh = felder.get("von") if "von" in felder else (None if alt_ganz else f"{alt_start:%H:%M}")
            bis_roh = felder.get("bis") if "bis" in felder else (f"{alt_ende:%H:%M}" if alt_ende and not alt_ganz
                                                                    else None)
            von = zeit_sauber(von_roh) if str(von_roh or "").strip() else None
            if str(von_roh or "").strip() and von is None:
                raise WertFehler(f"„{von_roh}“ ist keine Uhrzeit (HH:MM)")
            bis = zeit_sauber(bis_roh) if str(bis_roh or "").strip() else None
            if str(bis_roh or "").strip() and bis is None:
                raise WertFehler(f"„{bis_roh}“ ist keine Uhrzeit (HH:MM)")
            if von is None:
                raus["beginn"], raus["ende"] = tag.isoformat(), ""
            else:
                raus["beginn"] = f"{tag.isoformat()}T{von}"
                nachts = bool(bis) and bis < von and ("bis" in felder or bool(alt_ende and alt_ende.date() > alt_start.date()))
                ende = tag + _dt.timedelta(days=1) if nachts else tag       # Ende nach Mitternacht
                raus["ende"] = f"{ende.isoformat()}T{bis}" if bis and (bis > von or nachts) else ""
            raus["erinnert"] = ""
        for feld, grenze in (("ort", MAX_TITEL), ("notiz", MAX_NOTIZ)):
            if feld in felder:
                raus[feld] = str(felder.get(feld) or "").strip()[:grenze]
        if "wiederholung" in felder:
            w = str(felder.get("wiederholung") or "").strip().lower().replace("ä", "ae").replace("ö", "oe")
            w = "" if w in ("keine", "nein", "none") else w
            if w not in WIEDERHOLUNG:
                raise WertFehler(f"wiederholung: eins von {', '.join(k or 'keine' for k in WIEDERHOLUNG)}")
            raus["wiederholung"] = w
        if "erinnern" in felder:
            e = felder.get("erinnern")
            try:                                     # 0 = zur Startzeit (nicht „keine“ – 0 == False in Python)
                e = -1 if e is None or e is False or str(e).strip().lower() in ("", "keine") else int(e)
            except (TypeError, ValueError):
                raise WertFehler("erinnern: Minuten vorher als Zahl (-1 = keine)") from None
            if not -1 <= e <= MAX_ERINNERN_MIN:
                raise WertFehler(f"erinnern: -1 bis {MAX_ERINNERN_MIN} Minuten")
            raus["erinnern"], raus["erinnert"] = e, ""
        return raus

    def termin_dazu(self, **felder) -> int:
        if self.con.execute("SELECT count(*) FROM termine").fetchone()[0] >= MAX_EINTRAEGE:
            raise WertFehler(f"Höchstens {MAX_EINTRAEGE} Termine")
        return self.aendern([("termine", None, self._termin_felder(felder))])[0]

    def termin_setzen(self, nr: int, **felder) -> None:
        alt = self.zeile("termine", nr)
        if alt is None:
            raise WertFehler(f"Termin #{nr} gibt es nicht")
        self.aendern([("termine", nr, self._termin_felder(felder, alt))])

    def termin_loeschen(self, nr: int) -> bool:
        return bool(self.aendern([("termine", nr, None)])) if self.zeile("termine", nr) else False

    def vorkommen(self, von: _dt.date, bis: _dt.date) -> list[Vorkommen]:
        """Alle Termine zwischen von und bis (einschließlich), Wiederholungen ausgerollt, nach Zeit sortiert."""
        raus = []
        for t in self.zeilen("termine"):
            try:
                start, ganz = _zeitpunkt(t["beginn"])
                ende = _zeitpunkt(t["ende"])[0] if t.get("ende") else start
            except ValueError:
                continue
            dauer = ende - start
            for tag in _tage(start.date(), t.get("wiederholung") or "", von, bis):
                s = _dt.datetime.combine(tag, start.time())
                raus.append(Vorkommen(t, s, s + dauer, ganz))
        raus.sort(key=lambda v: (v.start.date(), not v.ganztags, v.start, v.termin["titel"].casefold()))
        return raus

    def erinnerungen(self, jetzt: _dt.datetime | None = None) -> list[Vorkommen]:
        """Fällige, noch nicht gemeldete Erinnerungen. Wer meldet, ruft danach `erinnert_markieren`."""
        jetzt = jetzt or _dt.datetime.now()
        raus = []
        for v in self.vorkommen(jetzt.date() - _dt.timedelta(days=1),
                                (jetzt + _dt.timedelta(minutes=MAX_ERINNERN_MIN)).date()):
            minuten = int(v.termin.get("erinnern", -1))
            if minuten < 0:
                continue
            start = v.start if not v.ganztags else _dt.datetime.combine(v.start.date(), _dt.time(8, 0))
            faellig = start - _dt.timedelta(minutes=minuten)
            if not faellig <= jetzt <= start + _dt.timedelta(seconds=VERPASST_S):
                continue
            if (v.termin.get("erinnert") or "") >= v.start.isoformat(timespec="minutes"):
                continue
            raus.append(v)
        return raus

    def erinnert_markieren(self, v: Vorkommen) -> bool:
        """Vorkommen als gemeldet merken. False, wenn ein anderer Teil (Sitzung oder Fenster) schneller war."""
        stempel = v.start.isoformat(timespec="minutes")
        with self.con:
            n = self.con.execute("UPDATE termine SET erinnert = ? WHERE id = ? AND erinnert < ?",
                                 (stempel, v.id, stempel)).rowcount
        return n > 0

    # -- Aufgaben --------------------------------------------------------------------------
    def _aufgabe_felder(self, felder: dict, neu: bool) -> dict:
        raus: dict = {}
        if "titel" in felder or neu:
            t = re.sub(r"\s+", " ", str(felder.get("titel") or "")).strip()
            if not t:
                raise WertFehler("Die Aufgabe braucht einen Titel")
            raus["titel"] = t[:MAX_TITEL]
        if "faellig" in felder:
            roh = felder.get("faellig")
            if roh in (None, "", False):
                raus["faellig"] = ""
            elif (d := datum_iso(roh)) is None:
                raise WertFehler(f"„{roh}“ ist kein Datum (TT.MM.JJJJ)")
            else:
                raus["faellig"] = d
        if "wichtig" in felder:
            try:
                w = int(felder.get("wichtig") or 0)
            except (TypeError, ValueError):
                raise WertFehler("wichtig: 0, 1 oder 2") from None
            raus["wichtig"] = max(0, min(2, w))
        if "notiz" in felder:
            raus["notiz"] = str(felder.get("notiz") or "").strip()[:MAX_NOTIZ]
        if "erledigt" in felder:
            raus["erledigt"] = 1 if felder.get("erledigt") else 0
            raus["erledigt_am"] = time.time() if felder.get("erledigt") else 0
        return raus

    def aufgabe_dazu(self, **felder) -> int:
        if self.con.execute("SELECT count(*) FROM aufgaben").fetchone()[0] >= MAX_EINTRAEGE:
            raise WertFehler(f"Höchstens {MAX_EINTRAEGE} Aufgaben")
        return self.aendern([("aufgaben", None, {**self._aufgabe_felder(felder, True), "erstellt": time.time()})])[0]

    def aufgabe_setzen(self, nr: int, **felder) -> None:
        if self.zeile("aufgaben", nr) is None:
            raise WertFehler(f"Aufgabe #{nr} gibt es nicht")
        self.aendern([("aufgaben", nr, self._aufgabe_felder(felder, False))])

    def aufgabe_loeschen(self, nr: int) -> bool:
        return bool(self.aendern([("aufgaben", nr, None)])) if self.zeile("aufgaben", nr) else False

    def aufgaben(self, erledigte: bool = False) -> list[dict]:
        """Offene zuerst: sehr wichtig vor normal, früh fällig vor spät, ohne Datum zuletzt; erledigte danach."""
        alle = self.zeilen("aufgaben")
        offen = [a for a in alle if not a["erledigt"]]
        offen.sort(key=lambda a: (-a["wichtig"], a["faellig"] or "9999", a["id"]))
        if not erledigte:
            return offen
        fertig = sorted((a for a in alle if a["erledigt"]), key=lambda a: -a["erledigt_am"])
        return offen + fertig


def erinnerung_text(v: Vorkommen, jetzt: _dt.datetime | None = None) -> str:
    """„📅 Zahnarzt – heute 15:00 (Praxis am Markt)“."""
    jetzt = jetzt or _dt.datetime.now()
    tag = ("heute" if v.start.date() == jetzt.date() else "morgen"
           if v.start.date() == jetzt.date() + _dt.timedelta(days=1) else f"am {v.start:%d.%m.}")
    zeit = "" if v.ganztags else f" {v.start:%H:%M}"
    ort = f" ({v.termin['ort']})" if v.termin.get("ort") else ""
    return f"📅 {v.termin['titel']} – {tag}{zeit}{ort}"


def faellige_melden(ordner: str | Path, jetzt: _dt.datetime | None = None) -> list[str]:
    """Für Sitzung und Fenster: fällige Erinnerungen des Planers in diesem Ordner holen und als gemeldet merken.
    Ohne Planer-Datei: nichts (es wird keine angelegt)."""
    p = Path(ordner) / DATEI
    if not p.is_file():
        return []
    planer = Planer.oeffnen(p)
    try:
        return [erinnerung_text(v, jetzt) for v in planer.erinnerungen(jetzt) if planer.erinnert_markieren(v)]
    finally:
        planer.schliessen()
