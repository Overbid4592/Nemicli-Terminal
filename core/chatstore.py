"""
chatstore.py - Chats je Persönlichkeit in einer Datenbank (SQLite).

Jede Persönlichkeit hat ihre Datei Profile/<Name>/Chats/chat_<name>.db; Chats aus der Zeit vor
den Profilen liegen in chats/chat_gemeinsam.db und sind für jede Persönlichkeit sichtbar.
Nummern bleiben über alle Datenbanken eindeutig (Suchindex: chat:<Profil>:<Nr>).

- Eine neue Runde hängt nur ihre Nachrichten an; nichts wird ganz neu geschrieben.
- Bilder (data:-URIs) liegen einmal je Inhalt in der Tabelle `bilder` (Fingerabdruck SHA-256);
  in der Nachricht steht nur der Verweis.
- Alte Einzeldateien (NNN.json + NNN.md) werden beim ersten Öffnen übernommen und nach vor_db/
  verschoben – nicht gelöscht.
- pruefen()/sichern()/reparieren(): Gesundheit der Datenbank und chat_backup_<name>.db daneben.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

try:                                     # exe-Modus: Daten liegen neben der exe
    from paths import ROOT as _ROOT
except Exception:                        # Selbsttest ohne Bootstrap
    _ROOT = Path(__file__).resolve().parent.parent

CHATS_DIR = _ROOT / "chats"                                    # gemeinsam (vor den Profilen)
_STANDARD = CHATS_DIR
VOR_DB = "vor_db"                                              # übernommene Einzeldateien
BILD_AB = 256                                                  # kürzere data:-URIs bleiben in der Nachricht
_BILD_VERWEIS = "nemibild:"
_VERWEIS = re.compile(re.escape(_BILD_VERWEIS) + r"([0-9a-f]{64})")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (id INTEGER PRIMARY KEY, titel TEXT, modell TEXT, aktualisiert TEXT,
                                  prompts TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS nachrichten (chat INTEGER NOT NULL, nr INTEGER NOT NULL, inhalt TEXT NOT NULL,
                                        PRIMARY KEY (chat, nr)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS bilder (hash TEXT PRIMARY KEY, daten TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS stand (schluessel TEXT PRIMARY KEY, wert TEXT);
"""


def ordner() -> Path:
    """Chats der aktiven Persönlichkeit – außer CHATS_DIR wurde umgelenkt (dann nur dort)."""
    if CHATS_DIR != _STANDARD:
        return CHATS_DIR
    try:
        import profilordner
        return profilordner.ordner("Chats", anlegen=False)       # _verbinden legt an
    except Exception:
        return CHATS_DIR


def _orte() -> list[Path]:
    eigen = ordner()
    return [eigen] if eigen == CHATS_DIR else [eigen, CHATS_DIR]


def _alle_orte() -> list[Path]:
    """Jeder Chat-Ort über alle Persönlichkeiten – für eindeutige Nummern."""
    eigen = ordner()
    return [CHATS_DIR] + (sorted(eigen.parent.parent.glob("*/Chats")) if eigen != CHATS_DIR else [])


def _name(ort: Path) -> str:
    return "gemeinsam" if ort == CHATS_DIR else ort.parent.name.lower()


def db_pfad(ort: Path | None = None) -> Path:
    ort = ort or ordner()
    soll = ort / f"chat_{_name(ort)}.db"
    if not soll.exists() and ort != CHATS_DIR:
        # Nach dem Umbenennen einer Persönlichkeit heißt die Datei im (mitgezogenen) Ordner noch wie früher.
        alte = [p for p in ort.glob("chat_*.db") if p.is_file()
                and not p.name.startswith("chat_backup_") and ".kaputt-" not in p.name]
        if len(alte) == 1:
            return alte[0]
    return soll


def backup_pfad(ort: Path | None = None) -> Path:
    ort = ort or ordner()
    return ort / f"chat_backup_{_name(ort)}.db"


# ---------------------------------------------------------------------------
# Datenbank
# ---------------------------------------------------------------------------

def _verbinden(ort: Path, anlegen: bool = True) -> sqlite3.Connection | None:
    pfad = db_pfad(ort)
    if not pfad.exists():
        if not anlegen and not _einzeldateien(ort):
            return None
        ort.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(pfad), timeout=10)
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.executescript(_SCHEMA)
        _uebernehmen(c, ort)
    except BaseException:
        c.close()                                               # offen bliebe die Datei für reparieren() gesperrt
        raise
    return c


def _einzeldateien(ort: Path) -> list[Path]:
    return sorted(p for p in ort.glob("*.json") if p.stem.isdigit()) if ort.is_dir() else []


def _uebernehmen(c: sqlite3.Connection, ort: Path) -> None:
    """Alte NNN.json (+ NNN.md) einmal übernehmen; danach liegen sie in vor_db/."""
    for p in _einzeldateien(ort):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            nr = int(d.get("id") or p.stem)
        except (OSError, ValueError, TypeError):
            continue                                            # unlesbar: bleibt liegen
        if c.execute("SELECT 1 FROM chats WHERE id=?", (nr,)).fetchone() is None:
            _schreiben(c, nr, list(d.get("messages") or []), list(d.get("prompts") or []),
                       str(d.get("model") or ""), str(d.get("updated") or ""), str(d.get("title") or ""))
            c.commit()
        ziel = ort / VOR_DB
        ziel.mkdir(exist_ok=True)
        for q in (p, p.with_suffix(".md")):
            if q.exists():
                try:
                    shutil.move(str(q), str(ziel / q.name))
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# Bilder nur einmal
# ---------------------------------------------------------------------------

def _bilder_raus(obj, neu: dict):
    """data:-URIs durch Verweise ersetzen; `neu` sammelt {hash: data-URI}."""
    if isinstance(obj, str):
        if obj.startswith("data:") and len(obj) > BILD_AB:
            h = hashlib.sha256(obj.encode("utf-8")).hexdigest()
            neu[h] = obj
            return _BILD_VERWEIS + h
        return obj
    if isinstance(obj, list):
        return [_bilder_raus(x, neu) for x in obj]
    if isinstance(obj, dict):
        return {k: _bilder_raus(v, neu) for k, v in obj.items()}
    return obj


def _bilder_rein(obj, holen):
    if isinstance(obj, str):
        if obj.startswith(_BILD_VERWEIS):
            return holen(obj[len(_BILD_VERWEIS):]) or obj
        return obj
    if isinstance(obj, list):
        return [_bilder_rein(x, holen) for x in obj]
    if isinstance(obj, dict):
        return {k: _bilder_rein(v, holen) for k, v in obj.items()}
    return obj


def _als_zeilen(messages: list) -> tuple[list[str], dict]:
    neu: dict = {}
    zeilen = [json.dumps(_bilder_raus(m, neu), ensure_ascii=False) for m in messages]
    return zeilen, neu


def _gespeichert(c: sqlite3.Connection, chat_id: int) -> list[str]:
    return [r[0] for r in c.execute("SELECT inhalt FROM nachrichten WHERE chat=? ORDER BY nr", (chat_id,))]


def _schreiben(c: sqlite3.Connection, chat_id: int, messages: list, prompts: list[str], model: str,
               zeit: str, titel: str = "", zeilen: list[str] | None = None, bilder: dict | None = None,
               alt: list[str] | None = None) -> None:
    """Nur die Nachrichten ab der ersten Abweichung neu – eine neue Runde hängt also nur an.
    `zeilen`/`bilder`: schon umgewandelte Nachrichten (sonst aus `messages`); `alt`: in dieser Transaktion
    schon gelesener Stand von `chat_id`."""
    if zeilen is None:
        zeilen, bilder = _als_zeilen(messages)
    if alt is None:
        alt = _gespeichert(c, chat_id)
    gleich = 0
    while gleich < min(len(alt), len(zeilen)) and alt[gleich] == zeilen[gleich]:
        gleich += 1
    # Bilder unveränderter Zeilen liegen schon in der Tabelle: nur die der neuen Zeilen übergeben
    neu = {h for z in zeilen[gleich:] if _BILD_VERWEIS in z for h in _VERWEIS.findall(z)} if bilder else set()
    c.executemany("INSERT OR IGNORE INTO bilder(hash, daten) VALUES (?, ?)",
                  [(h, d) for h, d in (bilder or {}).items() if h in neu])
    c.execute("DELETE FROM nachrichten WHERE chat=? AND nr>=?", (chat_id, gleich))
    c.executemany("INSERT INTO nachrichten(chat, nr, inhalt) VALUES (?, ?, ?)",
                  [(chat_id, i, zeilen[i]) for i in range(gleich, len(zeilen))])
    c.execute("INSERT OR REPLACE INTO chats(id, titel, modell, aktualisiert, prompts) VALUES (?, ?, ?, ?, ?)",
              (chat_id, titel or _title_from(prompts), model, zeit, json.dumps(prompts, ensure_ascii=False)))


def _ort_von(chat_id: int) -> Path | None:
    fehler = None
    for ort in _orte():
        try:
            c = _verbinden(ort, anlegen=False)
            if c is None:
                continue
            try:
                if c.execute("SELECT 1 FROM chats WHERE id=?", (int(chat_id),)).fetchone():
                    return ort
            finally:
                c.close()
        except sqlite3.Error as e:
            fehler = e
    if fehler is not None:                  # der Chat kann in der unlesbaren liegen: nicht als „gibt es nicht“ melden
        raise fehler
    return None


def _ordner_fuer(chat_id: int) -> Path:
    """Wo Chat `chat_id` liegt – ein neuer kommt zur aktiven Persönlichkeit."""
    return _ort_von(chat_id) or ordner()


def index_ref(chat_id: int) -> str:
    """Name im Suchindex: chat:<Profil>:<Nr> bei Profil-Chats, chat:<Nr> bei gemeinsamen."""
    ort = _ordner_fuer(chat_id)
    return f"chat:{chat_id}" if ort == CHATS_DIR else f"chat:{ort.parent.name}:{chat_id}"


def dateien() -> list[Path]:
    """Die Chat-Datenbanken, die die aktive Persönlichkeit sieht (ihre und die gemeinsame)."""
    return [db_pfad(o) for o in _orte() if db_pfad(o).exists()]


_HOECHSTE = "SELECT COALESCE(MAX(id), 0) FROM chats"
_MELDUNGEN: list[str] = []     # Reparaturen beim Zählen – beim_start() gibt sie aus


def _hoechste_nummer(ort: Path) -> int:
    """Höchste Chat-Nummer an einem Ort. Eine beschädigte Datenbank wird erst aus ihrer Sicherung geholt. Bleibt
    sie unlesbar, zählt die Sicherung – eine einzelne Datenbank hält die anderen nie auf."""
    for versuch in range(2):
        try:
            c = _verbinden(ort, anlegen=False)
            if c is None:
                return 0
            try:
                return int(c.execute(_HOECHSTE).fetchone()[0])
            finally:
                c.close()
        except (sqlite3.Error, OSError):
            if versuch:
                break
            try:
                meldung = reparieren(ort)
            except (sqlite3.Error, OSError) as e:
                meldung = f"Chat-Datenbank nicht reparierbar: {e}"
            if meldung:
                _MELDUNGEN.append(meldung if ort == ordner() else f"{_name(ort)}: {meldung}")
    if not backup_pfad(ort).exists():
        return 0
    try:
        c = sqlite3.connect(str(backup_pfad(ort)), timeout=10)
        try:
            return int(c.execute(_HOECHSTE).fetchone()[0])
        finally:
            c.close()
    except sqlite3.Error:
        return 0


def next_id() -> int:
    """Die nächste freie Chat-Nummer (über alle Persönlichkeiten und die gemeinsamen Chats)."""
    return max(map(_hoechste_nummer, _alle_orte()), default=0) + 1


def _title_from(prompts: list[str]) -> str:
    if not prompts:
        return "(leerer Chat)"
    t = prompts[0].strip().replace("\n", " ")
    return (t[:50] + "…") if len(t) > 50 else t


_AKTUELL: list = [None]        # laufender Chat (persona.chat_gewechselt)
_IM_KONTEXT: list = [[]]       # Nachrichten, die gerade im Kontext des Modells stehen (pricing.kuerzen)


def aktuell_setzen(chat_id) -> None:
    _AKTUELL[0] = chat_id


def aktueller_chat():
    return _AKTUELL[0]


def im_kontext_setzen(messages: list) -> None:
    _IM_KONTEXT[0] = list(messages or [])


def im_kontext() -> list:
    return _IM_KONTEXT[0]


def zusammenfuehren(alt: list, neu: list) -> list:
    """Gespeicherter Verlauf + neuer: Setzt `neu` ein aufgeräumtes Ende von `alt` fort
    (die ersten Nachrichten von `neu` = die letzten von `alt`) oder ist `neu` ein Stück
    daraus (letzte Runde zurückgenommen), bleibt der ausgelagerte Anfang erhalten – auch wenn
    einzelne Nachrichten inzwischen anders lauten. Ohne gemeinsame Nachricht (anderer Chat) gilt `neu`."""
    i = _versatz(alt, neu)
    return neu if i is None else alt[:i] + neu


def _versatz(alt: list, neu: list) -> int | None:
    """Ab welcher Stelle von `alt` setzt `neu` fort (siehe zusammenfuehren) – None, wenn nirgends."""
    if not alt or not neu:
        return None
    for i in range(len(alt)):
        if alt[i] != neu[0]:
            continue
        rest = len(alt) - i
        if (rest <= len(neu) and alt[i:] == neu[:rest]) or alt[i:i + len(neu)] == neu:
            return i
    return _aehnlicher_versatz(alt, neu)


def _aehnlicher_versatz(alt: list, neu: list) -> int | None:
    """Verschiebung mit den meisten gleichen Nachrichten: Der Kontext kann geladene Nachrichten geändert haben
    (zeichensperre, geänderte letzte Runde). Bei Gleichstand die hintere – sie behält mehr vom Anfang."""
    stellen: dict[str, list[int]] = {}
    for i, z in enumerate(alt):
        stellen.setdefault(str(z), []).append(i)
    treffer: dict[int, int] = {}
    for j, z in enumerate(neu):
        for i in stellen.get(str(z), ()):
            treffer[i - j] = treffer.get(i - j, 0) + 1
    if not treffer:
        return None
    return max(0, max(treffer, key=lambda v: (treffer[v], v)))


def _anschliessen(basis: list[str], zeilen: list[str]) -> list[str]:
    """Eigener gespeicherter Stand + Kontext. Passt keine Nachricht zusammen, kommt der Kontext dahinter:
    Der gespeicherte Teil ist dann ausgelagert und darf nicht verschwinden."""
    zeilen = _bilder_behalten(basis, zeilen)
    if basis and _versatz(basis, zeilen) is None:
        return basis + zeilen
    return zusammenfuehren(basis, zeilen)


def _bildlos(zeile: str, ersatz: str) -> str:
    """Zeile mit jedem Bild und jedem Bild-Platzhalter als „<bild>“ – zum Vergleich."""
    try:
        m = json.loads(zeile)
    except ValueError:
        return zeile
    if not isinstance(m, dict) or not isinstance(m.get("content"), list):
        return zeile
    teile = ["<bild>" if isinstance(t, dict) and (t.get("type") in ("image_url", "image") or t.get("text") == ersatz)
             else t for t in m["content"]]
    return json.dumps({**m, "content": teile}, ensure_ascii=False, sort_keys=True)


def _bilder_behalten(alt: list[str], neu: list[str]) -> list[str]:
    """Hat der Kontext alte Bilder durch den Platzhalter ersetzt (pricing.bilder_begrenzen), bleibt in der
    Datenbank die gespeicherte Zeile mit dem Bild."""
    try:
        from pricing import BILD_ERSATZ as ersatz
    except Exception:
        return neu
    marke = json.dumps(ersatz, ensure_ascii=False)
    if not alt or not any(marke in z for z in neu):
        return neu
    ka, kn = [_bildlos(z, ersatz) for z in alt], [_bildlos(z, ersatz) for z in neu]
    i = _versatz(ka, kn)
    if i is None:
        return neu
    return [alt[i + j] if marke in z and i + j < len(alt) and ka[i + j] == kn[j] else z
            for j, z in enumerate(neu)]


def _stand_schluessel(chat_id: int) -> str:
    return f"gespraech:{int(chat_id)}"


# Zuletzt von diesem Prozess gelesener oder geschriebener Stand je Chat: (Datenbank, Nr) → Zeilen.
# Weicht die Datenbank davon ab, hat ein anderes Fenster denselben Chat weitergeschrieben.
_EIGEN: dict[tuple[str, int], list[str]] = {}


def _eigen_schluessel(ort: Path, chat_id: int) -> tuple[str, int]:
    return str(db_pfad(ort)), int(chat_id)


def save(chat_id: int, messages: list, prompts: list[str], model: str, stand: str | None = None) -> int:
    """Speichert den Verlauf. Hat der Kontext aufgeräumt, bleibt der ausgelagerte Anfang in der
    Datenbank (und damit im Suchindex). `stand`: Stand des Gesprächs (Zusammenfassung des
    ausgelagerten Teils) – leer lässt den gespeicherten stehen.
    Rückgabe: die Nummer, unter der gespeichert wurde. Hat ein anderes Fenster den Chat seit dem
    eigenen letzten Stand weitergeschrieben und gingen dessen Nachrichten sonst verloren, wird
    der Verlauf als neuer Chat abgezweigt."""
    if not prompts:
        return chat_id  # leere Chats nicht anlegen
    ort = _ordner_fuer(chat_id)
    c = _verbinden(ort)
    try:
        zeilen, bilder = _als_zeilen(list(messages))
        if c.in_transaction:
            c.commit()
        # Prüfen und Schreiben in einer Schreib-Transaktion: ein zweites Fenster kann dazwischen nichts anhängen,
        # das der Abgleich nicht gesehen hat.
        c.execute("BEGIN IMMEDIATE")
        try:
            alt = _gespeichert(c, chat_id)
            eigen = _EIGEN.get(_eigen_schluessel(ort, chat_id))
            ergebnis = (_anschliessen(alt, zeilen) if alt == eigen          # gleiche Nachricht = gleiche Zeile
                        else zusammenfuehren(alt, _bilder_behalten(alt, zeilen)))
            if alt and alt != eigen and ergebnis[:len(alt)] != alt:
                ergebnis = _anschliessen(eigen or [], zeilen)     # eigener Stand: ausgelagerter Anfang bleibt dabei
                chat_id = _naechste_id(c, ort)      # gleiche Datenbank: Bild-Verweise bleiben gültig
                alt = []
            _schreiben(c, chat_id, [], prompts, model, datetime.now().strftime("%Y-%m-%d %H:%M"),
                       zeilen=ergebnis, bilder=bilder, alt=alt)
            if stand:
                c.execute("INSERT OR REPLACE INTO stand(schluessel, wert) VALUES (?, ?)",
                          (_stand_schluessel(chat_id), stand))
            c.commit()
        except BaseException:
            c.rollback()
            raise
        _EIGEN[_eigen_schluessel(ort, chat_id)] = list(ergebnis)
    finally:
        c.close()
    return chat_id


def _naechste_id(c: sqlite3.Connection, ort: Path) -> int:
    """Wie next_id, aber die eigene Datenbank über die offene Verbindung `c` (sie hält die Schreibsperre)."""
    eigen = db_pfad(ort)
    return max(int(c.execute(_HOECHSTE).fetchone()[0]),
               *(_hoechste_nummer(o) for o in _alle_orte() if db_pfad(o) != eigen), 0) + 1


def _bild(c: sqlite3.Connection, h: str) -> str | None:
    r = c.execute("SELECT daten FROM bilder WHERE hash=?", (h,)).fetchone()
    return r[0] if r else None


def md_path(chat_id: int) -> Path:
    """Frühere Kurzfassung NNN.md (gibt es nach der Übernahme nicht mehr)."""
    return _ordner_fuer(chat_id) / f"{chat_id:03d}.md"


def load(chat_id: int, merken: bool = False) -> dict | None:
    """`merken`: der Chat wird hier fortgesetzt – sein Stand gilt als eigener (siehe save)."""
    ort = _ort_von(chat_id)
    if ort is None:
        return None
    c = _verbinden(ort)
    try:
        kopf = c.execute("SELECT titel, modell, aktualisiert, prompts FROM chats WHERE id=?",
                         (int(chat_id),)).fetchone()
        if kopf is None:
            return None
        zeilen = _gespeichert(c, int(chat_id))
        nachrichten = [_bilder_rein(json.loads(z), lambda h: _bild(c, h)) for z in zeilen]
        if merken:
            _EIGEN[_eigen_schluessel(ort, chat_id)] = zeilen
        stand = c.execute("SELECT wert FROM stand WHERE schluessel=?", (_stand_schluessel(chat_id),)).fetchone()
        return {"id": int(chat_id), "title": kopf[0] or "", "model": kopf[1] or "", "updated": kopf[2] or "",
                "prompts": json.loads(kopf[3] or "[]"), "messages": nachrichten, "stand": (stand or [""])[0] or ""}
    except (sqlite3.Error, ValueError):
        return None
    finally:
        c.close()


def list_chats() -> list[dict]:
    """Alle gespeicherten Chats (neueste zuerst), als Meta-Dicts."""
    out = []
    for ort in _orte():
        try:
            c = _verbinden(ort, anlegen=False)
        except sqlite3.Error:                    # die andere Datenbank bleibt sichtbar
            continue
        if c is None:
            continue
        try:
            for nr, titel, modell, zeit, prompts in c.execute(
                    "SELECT id, titel, modell, aktualisiert, prompts FROM chats"):
                out.append({"id": nr, "title": titel or "", "model": modell or "", "updated": zeit or "",
                            "turns": len(json.loads(prompts or "[]")),
                            "profil": "" if ort == CHATS_DIR else ort.parent.name})
        except (sqlite3.Error, ValueError):
            continue
        finally:
            c.close()
    out.sort(key=lambda d: d["updated"], reverse=True)
    return out


def eigene() -> list[dict]:
    """Gespräche der aktiven Persönlichkeit mit mindestens einer Runde, neueste zuerst."""
    eigen = ordner()
    profil = "" if eigen == CHATS_DIR else eigen.parent.name
    return [c for c in list_chats() if c["profil"] == profil and c["turns"]]


def letzter() -> dict | None:
    """Das zuletzt benutzte Gespräch der aktiven Persönlichkeit – damit geht es beim Start weiter."""
    return next(iter(eigene()), None)


# ---------------------------------------------------------------------------
# Gesundheit und Sicherung
# ---------------------------------------------------------------------------

NICHT_PRUEFBAR = "gerade nicht prüfbar"          # gesperrt, belegt, Lesefehler – kein Beleg für einen Schaden


def _befund(e: sqlite3.Error) -> str:
    """Beschädigt ist die Datenbank nur, wenn SQLite genau das meldet."""
    if (getattr(e, "sqlite_errorcode", 0) or 0) & 0xFF in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
        return f"nicht lesbar: {e}"
    return f"{NICHT_PRUEFBAR}: {e}"


def pruefen(ort: Path | None = None) -> str:
    """'ok' – sonst, was SQLite an der Datenbank beanstandet ('fehlt', wenn es keine gibt; NICHT_PRUEFBAR …,
    wenn sie sich gerade nicht prüfen lässt)."""
    pfad = db_pfad(ort)
    if not pfad.exists():
        return "fehlt"
    try:
        c = sqlite3.connect(str(pfad), timeout=10)
        try:
            ergebnis = c.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            c.close()
    except sqlite3.Error as e:
        return _befund(e)
    return "ok" if ergebnis == "ok" else str(ergebnis)


def sichern(ort: Path | None = None) -> Path:
    """chat_backup_<name>.db neben der Datenbank – über die Sicherungsfunktion von SQLite, also auch
    während jemand schreibt in sich stimmig."""
    ort = ort or ordner()
    if pruefen(ort) != "ok":
        raise RuntimeError(f"Die Chat-Datenbank ist nicht in Ordnung ({pruefen(ort)}) – keine Sicherung "
                           "über die letzte gute.")
    try:
        bilder_aufraeumen(ort)
    except sqlite3.Error:
        pass                                    # gesperrt o. Ä.: beim nächsten Sichern
    ziel = backup_pfad(ort)
    tmp = ziel.with_suffix(".tmp")
    quelle = sqlite3.connect(str(db_pfad(ort)), timeout=10)
    try:
        kopie = sqlite3.connect(str(tmp))
        try:
            quelle.backup(kopie)
            kopie.execute("INSERT OR REPLACE INTO stand(schluessel, wert) VALUES ('gesichert', ?)",
                          (str(time.time()),))
            kopie.commit()
        finally:
            kopie.close()
        quelle.execute("INSERT OR REPLACE INTO stand(schluessel, wert) VALUES ('gesichert', ?)",
                       (str(time.time()),))
        quelle.commit()
    finally:
        quelle.close()
    tmp.replace(ziel)
    return ziel


def bilder_aufraeumen(ort: Path | None = None) -> int:
    """Bilder, auf die keine Nachricht, kein Prompt und kein Gesprächsstand mehr verweist, aus der Tabelle
    `bilder` löschen (Chat gelöscht, Verlauf zurückgenommen). In einer Schreib-Transaktion: kein anderes
    Fenster kann zwischen Zählen und Löschen ein Bild neu verwenden. Rückgabe: gelöschte Bilder."""
    ort = ort or ordner()
    if not db_pfad(ort).exists():
        return 0
    c = sqlite3.connect(str(db_pfad(ort)), timeout=10)
    try:
        c.execute("BEGIN IMMEDIATE")
        try:
            benutzt: set[str] = set()
            for sql in ("SELECT inhalt FROM nachrichten", "SELECT prompts FROM chats", "SELECT wert FROM stand"):
                for (text,) in c.execute(sql):
                    if text and _BILD_VERWEIS in text:
                        benutzt.update(_VERWEIS.findall(text))
            alle = [h for (h,) in c.execute("SELECT hash FROM bilder")]
            weg = [(h,) for h in alle if h not in benutzt]
            c.executemany("DELETE FROM bilder WHERE hash=?", weg)
            c.commit()
        except BaseException:
            c.rollback()
            raise
    finally:
        c.close()
    return len(weg)


def zuletzt_gesichert(ort: Path | None = None) -> float | None:
    if not db_pfad(ort).exists():
        return None
    try:
        c = sqlite3.connect(str(db_pfad(ort)), timeout=10)
        try:
            r = c.execute("SELECT wert FROM stand WHERE schluessel='gesichert'").fetchone()
        finally:
            c.close()
        return float(r[0]) if r else None
    except (sqlite3.Error, ValueError):
        return None


def reparieren(ort: Path | None = None) -> str | None:
    """Ist die Datenbank beschädigt und die Sicherung gesund: Sicherung zurückholen, die kaputte als
    chat_<name>.kaputt-<Zeit>.db daneben legen. Rückgabe: was passiert ist (None = alles in Ordnung)."""
    ort = ort or ordner()
    stand = pruefen(ort)
    if stand in ("ok", "fehlt"):
        return None
    if stand.startswith(NICHT_PRUEFBAR):             # die Sicherung ist älter: nie auf Verdacht tauschen
        return f"Chat-Datenbank {stand} – nichts geändert, beim nächsten Start wird erneut geprüft."
    sicherung = backup_pfad(ort)
    if not sicherung.exists() or pruefen_datei(sicherung) != "ok":
        return f"Chat-Datenbank beschädigt ({stand}) – keine gesunde Sicherung zum Zurückholen."
    kaputt = db_pfad(ort).with_name(f"{db_pfad(ort).stem}.kaputt-{time.strftime('%Y%m%d-%H%M%S')}.db")
    for endung in ("", "-wal", "-shm"):
        p = Path(str(db_pfad(ort)) + endung)
        if p.exists():
            p.replace(Path(str(kaputt) + endung))
    shutil.copy2(sicherung, db_pfad(ort))
    return f"Chat-Datenbank war beschädigt ({stand}) – die Sicherung ist zurückgeholt, die beschädigte liegt als {kaputt.name} daneben."


SICHERN_TAGE = 7               # so lange ohne Sicherung: die KI bietet eine an
AUTO_STUNDEN = 24              # die Kugel sichert im Vollbild, wenn die letzte länger her ist


def beim_start() -> str | None:
    """Gesundheit der Chat-Datenbank der aktiven Persönlichkeit; beschädigt: Sicherung zurückholen.
    Rückgabe: Meldung für den Nutzer (auch zu Datenbanken, die next_id reparieren musste) oder None."""
    try:
        eigene_meldung = reparieren()
    except Exception as e:
        eigene_meldung = f"Chat-Datenbank nicht prüfbar: {e}"
    meldungen = [*_MELDUNGEN, *([eigene_meldung] if eigene_meldung else [])]
    _MELDUNGEN.clear()
    return "\n".join(dict.fromkeys(meldungen)) or None


def faellig(ort: Path | None = None, stunden: float = SICHERN_TAGE * 24) -> bool:
    """Gibt es Chats, die seit `stunden` (oder noch nie) gesichert wurden?"""
    if not db_pfad(ort).exists():
        return False
    zuletzt = zuletzt_gesichert(ort)
    return zuletzt is None or time.time() - zuletzt > stunden * 3600


def pruefen_datei(pfad: Path) -> str:
    try:
        c = sqlite3.connect(str(pfad), timeout=10)
        try:
            return str(c.execute("PRAGMA quick_check").fetchone()[0])
        finally:
            c.close()
    except sqlite3.Error as e:
        return f"nicht lesbar: {e}"
