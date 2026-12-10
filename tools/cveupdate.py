"""
cveupdate.py - Die CVE-Liste über /update aktuell halten: Tagespakete der offiziellen Liste (cvelistV5) von GitHub.

Geholt wird nur, was seit dem Stand der eigenen Liste dazukam: je vollem Tag das Paket
„<Tag>_delta_CVEs_at_end_of_day.zip“, für heute das jüngste Stundenpaket. Größe und SHA-256 stehen in den
Release-Daten von GitHub und werden vor dem Einlesen geprüft. Die Pakete bleiben im Speicher, auf die Platte
wird nichts entpackt (gefahren.importieren_pakete). Nur GitHub-Hosts, jede Umleitung wird vorher geprüft.

Je Lauf höchstens MAX_TAGE Tage (GitHub erlaubt ohne Anmeldung 60 Abfragen je Stunde); der Rest kommt beim
nächsten /update. Die ganze Liste (rund 700 MB) lädt weiter nur der Nutzer selbst (/cve laden <ordner>).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta

import gefahren
import httpx

API = "https://api.github.com/repos/CVEProject/cvelistV5/releases"
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
KOPF = {"User-Agent": "NemiCLI-CVE-Update"}
MAX_TAGE = 30
MAX_UMLEITUNGEN = 5
API_MAX = 4 << 20
MAX_PAKET = 64 << 20
FRIST = httpx.Timeout(30.0, read=60.0)
_PAKET = re.compile(r"^(\d{4}-\d{2}-\d{2})_delta_CVEs_at_(end_of_day|\d{4}Z)\.zip$")
_TAG_HEUTE = re.compile(r"^cve_(\d{4}-\d{2}-\d{2})_\d{4}Z$")


class Fehlt(Exception):
    """Release gibt es (noch) nicht."""


def _host_erlaubt(url: httpx.URL) -> bool:
    return url.scheme == "https" and url.host in HOSTS


def _abruf(client: httpx.Client, url: str, grenze: int, kopf: dict | None = None) -> bytes:
    """GET mit geprüften Umleitungen und Größengrenze. 404 → Fehlt."""
    ziel = httpx.URL(url)
    for _ in range(MAX_UMLEITUNGEN + 1):
        if not _host_erlaubt(ziel):
            raise OSError(f"Umleitung zu {ziel.host} – nur GitHub ist erlaubt, abgebrochen")
        with client.stream("GET", ziel, headers=KOPF | (kopf or {})) as r:
            if r.is_redirect:
                ziel = ziel.join(r.headers.get("location", ""))
                continue
            if r.status_code == 404:
                raise Fehlt(str(ziel))
            if r.status_code != 200:
                raise OSError(f"GitHub antwortet mit {r.status_code}")
            roh = bytearray()
            for stueck in r.iter_bytes(1 << 16):
                roh += stueck
                if len(roh) > grenze:
                    raise OSError("Antwort größer als erwartet – verworfen")
            return bytes(roh)
    raise OSError("zu viele Umleitungen")


def _release(client: httpx.Client, pfad: str) -> dict:
    d = json.loads(_abruf(client, f"{API}/{pfad}", API_MAX, {"Accept": "application/vnd.github+json"}))
    if not isinstance(d, dict):
        raise OSError("unerwartete Antwort von GitHub")
    return d


def _paket_aus(rel: dict, tag: str) -> dict | None:
    """Das Tagespaket eines Releases: {"name", "url", "sha256", "groesse"} – nur mit SHA-256 und passender Größe."""
    for a in rel.get("assets") or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name") or "")
        m = _PAKET.match(name)
        digest = str(a.get("digest") or "")
        groesse = a.get("size")
        if (m and m.group(1) == tag and digest.startswith("sha256:") and len(digest) == 71
                and isinstance(groesse, int) and 0 < groesse <= MAX_PAKET):
            return {"name": name, "url": str(a.get("browser_download_url") or ""), "sha256": digest[7:].lower(),
                    "groesse": groesse}
    return None


def stand() -> str:
    """Stand der eigenen Liste (jüngstes Änderungsdatum, UTC) – leer, wenn keine Liste geladen ist."""
    s = gefahren.status()
    return str(s.get("quelle_stand") or "") if s.get("geladen") and s.get("anzahl") else ""


def tage(stand_text: str, heute: date) -> tuple[list[date], int]:
    """(volle Tage ab dem Tag des Stands bis gestern, höchstens MAX_TAGE · Zahl der Tage, die danach noch fehlen)."""
    try:
        ab = date.fromisoformat(stand_text[:10])
    except ValueError:
        return [], 0
    alle = [ab + timedelta(days=i) for i in range(max(0, (heute - ab).days))]
    return alle[:MAX_TAGE], max(0, len(alle) - MAX_TAGE)


def planen(client: httpx.Client, stand_text: str, heute: date) -> dict:
    """Welche Pakete fehlen: {"pakete": [...], "fehlen": [Tag], "rest": n}. Am ersten Tag ohne Paket ist Schluss:
    sonst rückte der Stand über die Lücke hinweg, und der Tag käme nie mehr dran."""
    volle, rest = tage(stand_text, heute)
    pakete, fehlen = [], []
    for t in volle:
        tag = t.isoformat()
        try:
            p = _paket_aus(_release(client, f"tags/cve_{tag}_at_end_of_day"), tag)
        except Fehlt:
            p = None
        if p is None:
            fehlen.append(tag)
            break
        pakete.append(p)
    if not rest and not fehlen:                       # heute: das jüngste Stundenpaket, wenn es von heute ist
        try:
            neu = _release(client, "latest")
            m = _TAG_HEUTE.match(str(neu.get("tag_name") or ""))
            if m and m.group(1) == heute.isoformat():
                p = _paket_aus(neu, m.group(1))
                if p:
                    pakete.append(p)
        except Fehlt:
            pass
    return {"pakete": pakete, "fehlen": fehlen, "rest": rest}


def laden(client: httpx.Client, paket: dict) -> bytes:
    """Ein Paket in den Speicher laden; Größe und SHA-256 müssen zu den Release-Daten passen."""
    daten = _abruf(client, paket["url"], paket["groesse"])
    if len(daten) != paket["groesse"] or hashlib.sha256(daten).hexdigest() != paket["sha256"]:
        raise OSError(f"{paket['name']}: Größe oder SHA-256 stimmen nicht – verworfen")
    return daten


def aktualisieren(on_status=None, *, client: httpx.Client | None = None, heute: date | None = None) -> dict:
    """Fehlende Tagespakete holen, prüfen, einlesen; danach gleicht die Wache installierte Software ab (CVE-001).
    Ergebnis: {"stand_vorher", "stand", "pakete", "mb", "zaehler", "fehlen", "rest", "wache", "hinweis"}."""
    def status(text: str) -> None:
        if on_status is not None:
            try:
                on_status(text)
            except Exception:
                pass

    vorher = stand()
    erg = {"stand_vorher": vorher, "stand": vorher, "pakete": 0, "mb": 0.0, "zaehler": {}, "fehlen": [], "rest": 0,
           "wache": {}, "hinweis": ""}
    if not vorher:
        erg["hinweis"] = "nicht geladen"
        return erg
    if gefahren.laeuft():
        erg["hinweis"] = "import läuft"
        return erg
    heute = heute or datetime.now(UTC).date()
    eigen = client is None
    client = client or httpx.Client(timeout=FRIST, follow_redirects=False)
    try:
        status("frage GitHub nach neuen Tagespaketen")
        plan = planen(client, vorher, heute)
        erg["fehlen"], erg["rest"] = plan["fehlen"], plan["rest"]
        daten = []
        for i, p in enumerate(plan["pakete"], 1):
            status(f"lade {p['name']} ({i}/{len(plan['pakete'])}, {p['groesse'] / 2**20:.1f} MB)")
            daten.append(laden(client, p))
    finally:
        if eigen:
            client.close()
    erg["pakete"] = len(daten)
    erg["mb"] = round(sum(len(d) for d in daten) / 2**20, 1)
    if not daten:
        return erg
    status(f"lese {len(daten)} Tagespaket(e) ein")
    erg["zaehler"] = gefahren.importieren_pakete(daten)
    erg["stand"] = stand()
    if erg["zaehler"].get("neu") or erg["zaehler"].get("aktualisiert"):
        status("Wache gleicht installierte Software ab")
        erg["wache"] = gefahren.wache_abgleich()
    return erg


def _tag(stand_text: str) -> str:
    try:
        return datetime.fromisoformat(stand_text[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return stand_text[:10] or "?"


def zeilen(erg: dict) -> tuple[bool, list[str]]:
    """(geklappt, Zeilen für /update)."""
    if erg.get("hinweis") == "nicht geladen":
        return True, [("⚠ CVE-Liste: noch nicht geladen – einmal die ganze Liste mit /cve laden <ordner> einlesen "
                       "(cvelistV5), danach hält /update sie aktuell.")]
    if erg.get("hinweis") == "import läuft":
        return True, ["⚠ CVE-Liste: ein Import läuft gerade (/cve status) – diesmal übersprungen."]
    z = erg.get("zaehler") or {}
    if not erg.get("pakete"):
        text = f"⚠ CVE-Liste ist aktuell (Stand {_tag(erg['stand'])})."
    else:
        text = (f"⚠ CVE-Liste: {erg['pakete']} Tagespaket(e) ({erg['mb']} MB, SHA-256 geprüft) – "
                f"{z.get('neu', 0)} neu, {z.get('aktualisiert', 0)} aktualisiert, {z.get('entfernt', 0)} zurückgezogen. "
                f"Stand {_tag(erg['stand_vorher'])} → {_tag(erg['stand'])}.")
    out = [text]
    if erg.get("fehlen"):
        out.append(f"   Bei GitHub (noch) kein Tagespaket für den {_tag(erg['fehlen'][0])} – hier angehalten, "
                   "der nächste /update versucht es wieder.")
    if erg.get("rest"):
        out.append(f"   Noch {erg['rest']} Tag(e) offen – der nächste /update holt sie.")
    w = erg.get("wache") or {}
    if w.get("fehler"):
        out.append(f"   Abgleich der Wache (CVE-001) nicht gelaufen: {w['fehler']}")
    return not z.get("abgebrochen"), out
