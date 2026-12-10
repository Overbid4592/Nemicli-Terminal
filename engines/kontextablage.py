"""
kontextablage.py - Gesprächsspeicher (KV-Cache) lokaler Modelle verschlüsselt auf der Platte.

Je Modell ein Ordner `<Modell>_kontext` neben der Modelldatei, angelegt beim Laden. Ginge der Cache verloren
(Modellwechsel, Leerlauf, Beenden, Wechsel in ein anderes Gespräch, llama.cpp vor einem Bild), wird er hier
abgelegt; beginnt ein Prompt mit einem abgelegten Gespräch, kommt der Cache von hier zurück, statt dass das
Modell alles neu liest.

Datei `<16 hex>.kv`: MAGIE, 8 Byte Grund-Nonce, dann Stücke zu höchstens STUECK Byte Klartext – je Stück 4 Byte
Länge, Chiffre, 16 Byte Tag. AES-256-GCM (Windows-Kryptografie über tresor), Nonce = Grund-Nonce + Stücknummer,
beim letzten Stück mit gesetztem höchsten Bit: vertauschte, fehlende oder angehängte Stücke scheitern an der
Echtheitsprüfung. Klartext: 4 Byte Länge des Kopfs, Kopf (JSON), Nutzlast des Motors.
Der Schlüssel (32 Zufalls-Bytes) liegt im Tresor, Bereich TRESOR_BEREICH.

`index.json` nennt je Datei die Modell-Kennung (Hash), die Länge und Hashes der Token-Präfixe an den Stellen, an
denen weitergelesen werden kann – keine Token, kein Text. Er ist nicht geschützt: Dateinamen gelten nur in der
festen Form, und jede Datei besteht ihre Echtheitsprüfung, bevor ein Motor etwas daraus bekommt.

Je Gespräch (Hash der Chat-Kennung) gilt eine Datei: ein neuer Stand ersetzt den alten. Daneben liegt
`<Name>.anl` (gleich verschlüsselt) mit der Anleitung, mit der das Gespräch begann – so beginnt der Prompt nach
einem Neustart wieder genau wie der abgelegte Cache. Grenzen je Modell: Anzahl und Gigabyte (`grenzen`).
"""

from __future__ import annotations

import array
import hashlib
import json
import os
import re
import secrets
import struct
import threading
import time
from pathlib import Path

MAGIE = b"NKV1"
STUECK = 16 << 20
TAG = 16
MIN_TOKEN = 2048                 # kürzere Gespräche liest das Modell schneller neu, als das Ablegen dauert
MIN_GEWINN = 1024                # so viele Token mehr als im Cache, sonst lohnt das Zurückholen nicht
PUNKT_ABSTAND = 1024             # Modelle ohne Zustand: alle so viele Token eine Stelle zum Weiterlesen
MAX_DATEIEN = 3                  # Vorgabe je Modell; ältere fallen weg (Config kontext_ablage_anzahl)
MAX_GB = 5.0                     # Vorgabe je Modell (Config kontext_ablage_gb)
ANZAHL_BEREICH = (1, 50)
GB_BEREICH = (0.5, 1000.0)
INDEX = "index.json"
ROH_VORSATZ = "roh_"             # Zwischendatei des llama-servers (Klartext, nur Sekunden)
WAISE_S = 3600                   # .kv ohne Index-Eintrag: erst nach so langer Zeit weg (schreibt gerade jemand)
ROH_ALT_S = 600                  # übrig gebliebene Zwischendatei (Absturz): nach so langer Zeit weg
TRESOR_BEREICH = "kontextablage"
_NAME = re.compile(r"^[0-9a-f]{16}\.kv$")
_NAME_ANL = re.compile(r"^[0-9a-f]{16}\.anl$")
_HASH = re.compile(r"^[0-9a-f]{32}$")
_sperre = threading.Lock()


def _config() -> dict:
    try:
        import config
        return config.load()
    except Exception:
        return {}


def an() -> bool:
    """Config `kontext_ablage` (Vorgabe an)."""
    return _config().get("kontext_ablage", True) is not False


def grenzen() -> tuple[int, int]:
    """(höchstens so viele Gespräche, höchstens so viele Bytes) je Modell, aus der Config oder die Vorgaben."""
    cfg = _config()
    anzahl, gb = cfg.get("kontext_ablage_anzahl"), cfg.get("kontext_ablage_gb")
    if not isinstance(anzahl, int) or isinstance(anzahl, bool) or not ANZAHL_BEREICH[0] <= anzahl <= ANZAHL_BEREICH[1]:
        anzahl = MAX_DATEIEN
    if not isinstance(gb, (int, float)) or isinstance(gb, bool) or not GB_BEREICH[0] <= gb <= GB_BEREICH[1]:
        gb = MAX_GB
    return anzahl, int(gb * (1 << 30))


def gespraech_hash(gespraech) -> str | None:
    """Hash einer Chat-Kennung (None: kein Gespräch bekannt)."""
    return None if gespraech is None else kennung_hash(f"gespraech|{gespraech}")


def _anl(datei: str) -> str:
    return datei[:-3] + ".anl"


def ordner(modelldatei: Path, name: str) -> Path:
    """Der Kontext-Ordner von Modell `name` neben seiner Datei."""
    sauber = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._") or "modell"
    return Path(modelldatei).parent / f"{sauber}_kontext"


def anlegen(modelldatei: Path, name: str) -> Path | None:
    """Ordner anlegen und aufräumen: alte Zwischendateien, alte Dateien ohne Index-Eintrag."""
    pfad = ordner(modelldatei, name)
    try:
        pfad.mkdir(exist_ok=True)
        bekannt = {e["datei"] for e in _index(pfad)}
        bekannt |= {_anl(d) for d in bekannt}
        jetzt = time.time()
        for datei in pfad.iterdir():
            if datei.name.startswith(ROH_VORSATZ):
                alt = ROH_ALT_S
            elif (_NAME.match(datei.name) or _NAME_ANL.match(datei.name)) and datei.name not in bekannt:
                alt = WAISE_S
            else:
                continue
            if datei.is_file() and jetzt - datei.stat().st_mtime > alt:
                datei.unlink(missing_ok=True)
    except OSError:
        return None
    return pfad


def roh_name() -> str:
    """Name für eine Zwischendatei (gültig für llama-server: Buchstaben, Ziffern, _ und .)."""
    return f"{ROH_VORSATZ}{secrets.token_hex(8)}.bin"


# -- Schlüssel und Verschlüsselung ------------------------------------------------------

def _schluessel() -> bytes | None:
    """Schlüssel aus dem Tresor (beim ersten Mal angelegt). Ohne Windows-Kryptografie: None – dann wird nichts
    abgelegt."""
    try:
        import tresor
        if not tresor.verfuegbar():
            return None
        wert = tresor.wert_oder_neu(TRESOR_BEREICH, "schluessel", lambda: secrets.token_hex(32))
        roh = bytes.fromhex(wert)
        return roh if len(roh) == 32 else None
    except Exception:
        return None


def _aes(schluessel: bytes, nonce: bytes, daten: bytes, tag: bytes | None = None) -> tuple[bytes, bytes]:
    import tresor
    return tresor.aes_gcm(schluessel, nonce, daten, tag)


def _nonce(basis: bytes, i: int, letztes: bool) -> bytes:
    return basis + struct.pack(">I", i | (0x80000000 if letztes else 0))


def _teile_lesen(teil, groesse: int):
    """Ein Teil des Klartexts in Blöcken: bytes-artig oder eine Datei (Path)."""
    if isinstance(teil, Path):
        with open(teil, "rb") as f:
            while block := f.read(groesse):
                yield block
    else:
        mv = memoryview(teil).cast("B")
        for i in range(0, len(mv), groesse):
            yield mv[i:i + groesse]


def _stuecke(teile: list, groesse: int):
    """Die Teile hintereinander, neu geschnitten in Stücke zu genau `groesse` Byte (das letzte kürzer)."""
    puffer = bytearray()
    for teil in teile:
        for block in _teile_lesen(teil, groesse):
            i = 0
            while i < len(block):
                nimm = min(groesse - len(puffer), len(block) - i)
                puffer += block[i:i + nimm]
                i += nimm
                if len(puffer) == groesse:
                    yield bytes(puffer)
                    puffer = bytearray()
    if puffer:
        yield bytes(puffer)


def _verschluesselt_schreiben(pfad: Path, schluessel: bytes, teile: list) -> None:
    basis = secrets.token_bytes(8)
    tmp = pfad.with_name(pfad.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(MAGIE + basis)
            vorher, i = None, 0
            for stueck in _stuecke(teile, STUECK):
                if vorher is not None:
                    chiffre, tag = _aes(schluessel, _nonce(basis, i, False), vorher)
                    f.write(struct.pack(">I", len(chiffre)) + chiffre + tag)
                    i += 1
                vorher = stueck
            chiffre, tag = _aes(schluessel, _nonce(basis, i, True), vorher or b"")
            f.write(struct.pack(">I", len(chiffre)) + chiffre + tag)
        os.replace(tmp, pfad)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _entschluesselt(pfad: Path, schluessel: bytes):
    """Die Klartext-Stücke der Datei; ValueError bei kaputter oder veränderter Datei."""
    groesse = pfad.stat().st_size
    with open(pfad, "rb") as f:
        if f.read(4) != MAGIE:
            raise ValueError("keine Kontext-Datei")
        basis = f.read(8)
        if len(basis) != 8:
            raise ValueError("Kontext-Datei abgeschnitten")
        i = 0
        while True:
            kopf = f.read(4)
            if len(kopf) != 4:
                raise ValueError("Kontext-Datei abgeschnitten")
            n = struct.unpack(">I", kopf)[0]
            if n > STUECK:
                raise ValueError("Kontext-Datei: Stück zu groß")
            chiffre, tag = f.read(n), f.read(TAG)
            if len(chiffre) != n or len(tag) != TAG:
                raise ValueError("Kontext-Datei abgeschnitten")
            letztes = f.tell() == groesse
            yield _aes(schluessel, _nonce(basis, i, letztes), chiffre, tag)[0]
            if letztes:
                return
            i += 1


# -- Index -----------------------------------------------------------------------------

def kennung_hash(kennung: str) -> str:
    return hashlib.sha256(kennung.encode("utf-8")).hexdigest()[:32]


def _hashes(ids: list, stellen) -> dict[int, str]:
    """Hash des Präfixes ids[:p] für jede Stelle p (eine Runde über die Token)."""
    h, ab, raus = hashlib.sha256(), 0, {}
    for p in sorted({int(p) for p in stellen if 0 < int(p) <= len(ids)}):
        h.update(array.array("q", ids[ab:p]).tobytes())
        ab = p
        raus[p] = h.copy().hexdigest()[:32]
    return raus


def _eintrag_gueltig(e) -> bool:
    try:
        return (isinstance(e, dict) and isinstance(e.get("datei"), str) and bool(_NAME.match(e["datei"]))
                and bool(_HASH.match(e.get("kennung", ""))) and isinstance(e.get("n"), int)
                and isinstance(e.get("frei"), bool) and isinstance(e.get("zeit"), (int, float))
                and isinstance(e.get("zustaende"), list) and all(isinstance(p, int) for p in e["zustaende"])
                and isinstance(e.get("punkte"), dict)
                and all(k.isdigit() and isinstance(v, str) and _HASH.match(v) for k, v in e["punkte"].items())
                and (e.get("gespraech") is None or bool(_HASH.match(str(e["gespraech"])))))
    except Exception:
        return False


def _index(pfad: Path) -> list[dict]:
    try:
        daten = json.loads((pfad / INDEX).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    eintraege = daten.get("eintraege") if isinstance(daten, dict) else None
    return [e for e in eintraege if _eintrag_gueltig(e)] if isinstance(eintraege, list) else []


def _index_schreiben(pfad: Path, eintraege: list[dict]) -> None:
    tmp = pfad / (INDEX + ".tmp")
    tmp.write_text(json.dumps({"format": 1, "eintraege": eintraege}), encoding="utf-8")
    os.replace(tmp, pfad / INDEX)


def _weg(pfad: Path, eintraege: list[dict]) -> None:
    for e in eintraege:
        (pfad / e["datei"]).unlink(missing_ok=True)
        (pfad / _anl(e["datei"])).unlink(missing_ok=True)


def _begrenzt(eintraege: list[dict]) -> tuple[list[dict], list[dict]]:
    """(bleiben, weg) nach `grenzen`, neueste zuerst; der neueste Stand bleibt immer."""
    anzahl, maximal = grenzen()
    bleiben, summe = [], 0
    for e in sorted(eintraege, key=lambda e: -e["zeit"]):
        groesse = int(e.get("bytes") or 0)
        if bleiben and (len(bleiben) >= anzahl or summe + groesse > maximal):
            break                                        # ab hier alles Ältere
        bleiben.append(e)
        summe += groesse
    return bleiben, [e for e in eintraege if e not in bleiben]


# -- Ablegen und Zurückholen -----------------------------------------------------------

def schreiben(pfad: Path, kennung: str, ids: list, zustaende: list, frei: bool, kopf: dict, nutzlast,
              schluessel: bytes | None = None, gespraech=None, anleitung: str | None = None) -> dict | None:
    """Den Cache von `ids` ablegen. `zustaende`: Stellen, an denen der Motor weiterlesen kann; `frei`: an jeder
    Stelle (Modell ohne Zustand). `nutzlast`: bytes-artig oder eine Datei. Ein älterer Stand desselben
    Gesprächs fällt weg – mit `gespraech` (Chat-Kennung) jeder frühere Stand dieses Chats, sonst einer, dessen
    Token hier weitergehen –, ein gleicher bleibt (dann wird nichts geschrieben). `anleitung` liegt verschlüsselt
    daneben (`anleitung`). Gibt den Index-Eintrag zurück."""
    n = len(ids)
    schluessel = schluessel or _schluessel()
    if n < MIN_TOKEN or schluessel is None or pfad is None:
        return None
    kh, gh = kennung_hash(kennung), gespraech_hash(gespraech)
    zustaende = sorted({int(p) for p in zustaende if 0 < int(p) <= n} | {n})
    stellen = set(zustaende) | (set(range(PUNKT_ABSTAND, n, PUNKT_ABSTAND)) if frei else set())
    with _sperre:
        alt = _index(pfad)
        eigene = [e for e in alt if e["kennung"] == kh and e["n"] <= n]
        hashes = _hashes(ids, stellen | {e["n"] for e in eigene})
        for e in eigene:
            if e["n"] == n and e["punkte"].get(str(n)) == hashes[n] and (pfad / e["datei"]).is_file():
                e["zeit"] = time.time()                  # derselbe Stand liegt schon da
                _index_schreiben(pfad, alt)
                return e
        ueberholt = [e for e in eigene if e["punkte"].get(str(e["n"])) == hashes.get(e["n"])]
        if gh is not None:
            ueberholt += [e for e in alt if e.get("gespraech") == gh and e not in ueberholt]
        name = f"{secrets.token_hex(8)}.kv"
        kopf_roh = json.dumps(kopf).encode("utf-8")
        _verschluesselt_schreiben(pfad / name, schluessel, [struct.pack(">I", len(kopf_roh)), kopf_roh, nutzlast])
        if anleitung:
            try:
                _verschluesselt_schreiben(pfad / _anl(name), schluessel, [anleitung.encode("utf-8")])
            except OSError:
                (pfad / _anl(name)).unlink(missing_ok=True)
        eintrag = {"datei": name, "kennung": kh, "n": n, "frei": bool(frei), "zeit": time.time(),
                   "zustaende": zustaende, "punkte": {str(p): hashes[p] for p in sorted(stellen)},
                   "bytes": (pfad / name).stat().st_size}
        if gh is not None:
            eintrag["gespraech"] = gh
        bleiben, zu_viel = _begrenzt([e for e in alt if e not in ueberholt] + [eintrag])
        _weg(pfad, ueberholt + zu_viel)
        _index_schreiben(pfad, bleiben)
        return eintrag


def anleitung(pfad: Path | None, kennung: str, gespraech, schluessel: bytes | None = None) -> str | None:
    """Die Anleitung, mit der der neueste abgelegte Stand dieses Gesprächs begann – oder None."""
    gh = gespraech_hash(gespraech)
    if pfad is None or gh is None:
        return None
    kh = kennung_hash(kennung)
    eigene = sorted((e for e in _index(pfad) if e["kennung"] == kh and e.get("gespraech") == gh),
                    key=lambda e: -e["zeit"])
    datei = pfad / _anl(eigene[0]["datei"]) if eigene else None
    if datei is None or not datei.is_file() or (schluessel := schluessel or _schluessel()) is None:
        return None
    try:
        return b"".join(_entschluesselt(datei, schluessel)).decode("utf-8")
    except (ValueError, OSError, UnicodeDecodeError):
        return None


def hat_eintraege(pfad: Path | None, kennung: str) -> bool:
    """Liegt für diese Kennung etwas ab?"""
    if pfad is None:
        return False
    kh = kennung_hash(kennung)
    return any(e["kennung"] == kh for e in _index(pfad))


def schon_da(pfad: Path | None, kennung: str, ids: list) -> bool:
    """Liegt genau dieser Stand schon ab (dann lohnt kein neues Ablegen)?"""
    if pfad is None or not ids:
        return False
    kh, n = kennung_hash(kennung), len(ids)
    gleich = [e for e in _index(pfad) if e["kennung"] == kh and e["n"] == n and (pfad / e["datei"]).is_file()]
    return bool(gleich) and any(e["punkte"].get(str(n)) == _hashes(ids, [n])[n] for e in gleich)


def finden(pfad: Path, kennung: str, ids: list, schon: int = 0) -> dict | None:
    """Der abgelegte Stand, der den längsten Anfang von `ids` hält (mindestens MIN_GEWINN mehr als die `schon`
    im Cache liegenden Token, höchstens len(ids) - 1: ein Token liest der Motor immer selbst).
    {"eintrag", "pos"} oder None."""
    if pfad is None or not ids:
        return None
    kh = kennung_hash(kennung)
    kandidaten = []
    for e in _index(pfad):
        if e["kennung"] != kh:
            continue
        stellen = [int(p) for p in e["punkte"] if schon + MIN_GEWINN <= int(p) < len(ids)
                   and (e["frei"] or int(p) in e["zustaende"])]
        kandidaten += [(p, e) for p in stellen]
    if not kandidaten:
        return None
    hashes = _hashes(ids, {p for p, _ in kandidaten})
    treffer = [(p, e) for p, e in kandidaten if e["punkte"][str(p)] == hashes.get(p)]
    if not treffer:
        return None
    p, e = max(treffer, key=lambda t: (t[0], t[1]["zeit"]))
    return {"eintrag": e, "pos": p}


def lesen(pfad: Path, eintrag: dict, ziel: Path | None = None,
          schluessel: bytes | None = None) -> tuple[dict, bytes | None] | None:
    """(Kopf, Nutzlast) einer abgelegten Datei; mit `ziel` geht die Nutzlast in diese Datei (Nutzlast None).
    Besteht die Datei die Echtheitsprüfung nicht, fällt sie samt Eintrag weg: None."""
    schluessel = schluessel or _schluessel()
    datei = pfad / eintrag["datei"]
    if schluessel is None or not _NAME.match(eintrag["datei"]) or not datei.is_file():
        return None
    puffer, kopf, aus = bytearray(), None, None
    try:
        for stueck in _entschluesselt(datei, schluessel):
            if kopf is None:
                puffer += stueck
                if len(puffer) < 4 or len(puffer) < 4 + (laenge := struct.unpack(">I", puffer[:4])[0]):
                    continue
                kopf = json.loads(bytes(puffer[4:4 + laenge]).decode("utf-8"))
                if not isinstance(kopf, dict):
                    raise ValueError("Kopf ist kein Objekt")
                rest = bytes(puffer[4 + laenge:])
                puffer = bytearray()
                if ziel is not None:
                    aus = open(ziel, "wb")
                stueck = rest
            if aus is not None:
                aus.write(stueck)
            else:
                puffer += stueck
        if kopf is None:
            raise ValueError("Kontext-Datei ohne Kopf")
    except (ValueError, OSError, UnicodeDecodeError):
        if aus is not None:
            aus.close()
            aus = None
            Path(ziel).unlink(missing_ok=True)
        entfernen(pfad, [eintrag["datei"]])
        return None
    finally:
        if aus is not None:
            aus.close()
    return kopf, (None if ziel is not None else bytes(puffer))


def entfernen(pfad: Path, dateien: list[str] | None = None) -> int:
    """Abgelegte Stände löschen (None: alle). Gibt die Zahl der gelöschten zurück."""
    with _sperre:
        alt = _index(pfad)
        weg = [e for e in alt if dateien is None or e["datei"] in dateien]
        _weg(pfad, weg)
        try:
            _index_schreiben(pfad, [e for e in alt if e not in weg])
        except OSError:
            pass
        if dateien is None and pfad.is_dir():            # auch Dateien, die der Index nicht (mehr) kennt
            for datei in pfad.iterdir():
                if _NAME.match(datei.name) or _NAME_ANL.match(datei.name):
                    datei.unlink(missing_ok=True)
        return len(weg)


def stand(pfad: Path | None) -> tuple[int, int]:
    """(Zahl der abgelegten Gespräche, Bytes zusammen)."""
    if pfad is None or not pfad.is_dir():
        return 0, 0
    eintraege = [e for e in _index(pfad) if (pfad / e["datei"]).is_file()]
    return len(eintraege), sum((pfad / e["datei"]).stat().st_size for e in eintraege)
