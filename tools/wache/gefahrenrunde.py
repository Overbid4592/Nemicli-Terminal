"""Gefahren-Runde: einmal am Tag die Lücken, die gerade aktiv angegriffen werden, und die eigenen Python-Pakete.

  KEV     NVD-API 2.0 mit hasKev: jede Lücke aus dem CISA-Katalog „Known Exploited Vulnerabilities“ samt
          Anwendungs-CPEs mit Versionsbereich, Aufnahme in den Katalog und geforderter Maßnahme. Ohne Schlüssel.
          Erster Abruf alles, danach nur die Änderungen seit dem letzten Stand (lastModStartDate); alle
          VOLL_TAGE wieder alles, damit Gestrichenes verschwindet. Kompakt in KEV_DATEI.
  Pakete  die installierten Python-Pakete bei OSV.dev (luecken.pruefen); Ergebnis in PAKET_DATEI.
  Server  veröffentlichte Sicherheitsmeldungen (GitHub Security Advisories) lokaler KI-Server aus KI_SERVER;
          Ergebnis in SERVER_DATEI. Was beim ersten Abruf eines Programms schon bekannt ist, bildet die Basis;
          CVE-001 meldet nur, was danach dazukommt (Schwere hoch oder kritisch).

Ausgewertet wird lokal in CVE-001 (schwachstellen.pruefen): derselbe Alarm, dieselbe erhöhte Aufmerksamkeit
(nie gedämpft, kein Lernen als Normalbild, der Vorprüfer schließt nichts). Abgleich vorsichtig: Das Produkt aus
der CPE steckt im Programmnamen und erklärt ihn, der Hersteller passt, die Version liegt sicher im Bereich –
ohne Bereich und ohne genaue Version gilt nichts als betroffen.

Nur Negativwissen aus fremder Quelle: Daten, keine Anweisungen; nichts davon macht etwas harmlos.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path

from . import ORDNER

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
SEITE = 2000                         # Höchstwert der NVD je Seite
NVD_PAUSE_S = 6.5                    # ohne Schlüssel: 5 Abfragen je 30 s
NVD_FENSTER_TAGE = 110               # Änderungsabfrage: die NVD erlaubt höchstens 120 Tage
VOLL_TAGE = 30
TAKT_S = 86_400.0
VERSUCH_S = 3_600.0                  # nach einem Fehlschlag frühestens so spät wieder
FRIST_S = 180.0
MAX_BYTES = 150 * 2**20
KEV_DATEI = ORDNER / "kev_bereiche.json"
PAKET_DATEI = ORDNER / "paket_funde.json"
STAND_DATEI = ORDNER / "gefahrenrunde.json"
SERVER_DATEI = ORDNER / "ki_server_luecken.json"
GHSA_URL = "https://api.github.com/repos/{repo}/security-advisories?state=published&per_page=100"
KI_SERVER = {                        # Schlüssel -> (GitHub-Repository, Anzeigename)
    "koboldcpp": ("LostRuins/koboldcpp", "KoboldCpp"),
    "textgen": ("oobabooga/textgen", "text-generation-webui"),
}
SERVER_MELDEN = ("critical", "high")
_STEUER = re.compile(r"[\x00-\x1f\x7f]+")

_GENERISCH = {"x64", "x86", "amd64", "arm64", "win64", "win32", "bit", "version", "edition", "the", "for", "and",
              "inc", "ltd", "gmbh", "corp", "corporation", "llc", "team", "community", "development", "foundation",
              "software", "project"}
_WORT = re.compile(r"[a-z0-9]+")
_lock = threading.Lock()
_kev_cache: tuple[tuple, dict] = ((), {})
_client_geteilt = None


# ---------------------------------------------------------------- Dateien

def _lesen(pfad: Path, ersatz):
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ersatz


def _schreiben(pfad: Path, daten) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, pfad)


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# ---------------------------------------------------------------- NVD

def _get(url: str) -> dict:
    global _client_geteilt
    import netzhilfe
    if _client_geteilt is None:
        _client_geteilt = netzhilfe.GeteilterClient(headers={"User-Agent": "NemiCLI-Wache"}, timeout=60.0)
    return netzhilfe.abrufen(_client_geteilt(), "GET", url, frist_s=FRIST_S,
                             max_bytes=MAX_BYTES).raise_for_status().json()


def _cvss(metrics: dict) -> float:
    for art in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        for m in metrics.get(art) or []:
            try:
                return float(m["cvssData"]["baseScore"])
            except (KeyError, TypeError, ValueError):
                continue
    return 0.0


def kev_aus_nvd(daten: dict) -> dict[str, dict]:
    """Eine NVD-Seite → {CVE: {seit, frist, massnahme, name, cvss, b}}; b = Anwendungs-CPEs als
    [hersteller, produkt, version, ab_inkl, ab_exkl, bis_inkl, bis_exkl]. Nur Einträge mit KEV-Datum."""
    raus = {}
    for v in daten.get("vulnerabilities") or []:
        c = v.get("cve") or {}
        cid = str(c.get("id") or "")
        if not cid or not c.get("cisaExploitAdd"):
            continue
        bereiche = []
        for conf in c.get("configurations") or []:
            for node in conf.get("nodes") or []:
                for m in node.get("cpeMatch") or []:
                    teile = str(m.get("criteria") or "").split(":")
                    if not m.get("vulnerable") or len(teile) < 6 or teile[2] != "a":
                        continue
                    bereiche.append([teile[3], teile[4], teile[5], str(m.get("versionStartIncluding") or ""),
                                     str(m.get("versionStartExcluding") or ""), str(m.get("versionEndIncluding") or ""),
                                     str(m.get("versionEndExcluding") or "")])
        raus[cid] = {"seit": str(c.get("cisaExploitAdd") or ""), "frist": str(c.get("cisaActionDue") or ""),
                     "massnahme": str(c.get("cisaRequiredAction") or "")[:300],
                     "name": str(c.get("cisaVulnerabilityName") or "")[:200], "cvss": _cvss(c.get("metrics") or {}),
                     "b": bereiche[:200]}
    return raus


def nvd_holen(get=None, start: float | None = None, ende: float | None = None, pause=time.sleep) -> dict[str, dict]:
    """Alle KEV-Lücken (oder die zwischen start und ende geänderten), seitenweise."""
    get = get or _get
    raus: dict[str, dict] = {}
    index = 0
    while True:
        parameter = {"resultsPerPage": SEITE, "startIndex": index}
        if start is not None:
            parameter.update(lastModStartDate=_iso(start), lastModEndDate=_iso(ende or time.time()))
        daten = get(f"{NVD_URL}?hasKev&{urllib.parse.urlencode(parameter)}")
        raus.update(kev_aus_nvd(daten))
        gesamt, anzahl = int(daten.get("totalResults") or 0), len(daten.get("vulnerabilities") or [])
        index += anzahl
        if not anzahl or index >= gesamt:
            return raus
        pause(NVD_PAUSE_S)


def kev_aktualisieren(get=None, jetzt: float | None = None, pause=time.sleep) -> dict:
    """KEV_DATEI auf den neuesten Stand: alles, wenn es noch keinen Stand gibt, er zu alt ist oder der letzte
    volle Abruf VOLL_TAGE her ist; sonst nur die Änderungen."""
    jetzt = time.time() if jetzt is None else jetzt
    alt = _lesen(KEV_DATEI, {})
    cves, stand, voll_zeit = dict(alt.get("cves") or {}), float(alt.get("stand") or 0), float(alt.get("voll") or 0)
    voll = (not cves or jetzt - stand > NVD_FENSTER_TAGE * 86_400 or jetzt - voll_zeit > VOLL_TAGE * 86_400)
    if voll:
        neu = nvd_holen(get, pause=pause)
        if not neu:
            raise ValueError("NVD lieferte keine KEV-Einträge")
        vorher = set(cves)
        cves, voll_zeit = neu, jetzt
        dazu = len(set(cves) - vorher) if vorher else 0
    else:
        neu = nvd_holen(get, start=stand - 3_600, ende=jetzt, pause=pause)
        dazu = len(set(neu) - set(cves))
        cves.update(neu)
    _schreiben(KEV_DATEI, {"stand": jetzt, "voll": voll_zeit, "cves": cves})
    return {"cves": len(cves), "neu": dazu, "geaendert": len(neu), "voll": voll}


def kev_laden() -> dict[str, dict]:
    """KEV-Stand aus KEV_DATEI (zwischengespeichert je Änderungszeit); {} ohne Datei."""
    global _kev_cache
    try:
        kennung = (str(KEV_DATEI), KEV_DATEI.stat().st_mtime_ns)
    except OSError:
        return {}
    with _lock:
        if _kev_cache[0] == kennung:
            return _kev_cache[1]
    cves = dict(_lesen(KEV_DATEI, {}).get("cves") or {})
    with _lock:
        _kev_cache = (kennung, cves)
    return cves


# ---------------------------------------------------------------- Abgleich

def _worte(text: str) -> set[str]:
    return set(_WORT.findall(str(text or "").lower().replace("\\", "")))


def passt(name: str, hersteller: str, cpe_hersteller: str, cpe_produkt: str) -> bool:
    """Gehört die CPE zu diesem Programm? Das Produkt steckt ganz im Namen, der Rest des Namens ist Hersteller,
    Zahl oder Füllwort (sonst trifft „chrome“ auch „Chrome Remote Desktop“), und der Hersteller passt."""
    produkt = {w for w in _worte(cpe_produkt) if not w.isdigit()} or _worte(cpe_produkt)
    namen = _worte(name)
    if not produkt or not produkt <= namen:
        return False
    cpe_her = _worte(cpe_hersteller)
    if not cpe_her & (namen | _worte(hersteller)):
        return False
    rest = {w for w in namen - produkt - cpe_her - _worte(hersteller) if not w.isdigit() and len(w) > 2}
    return not rest - _GENERISCH


def _teile(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", str(v or ""))[:6])


def _vergleich(a: tuple, b: tuple) -> int:
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return (a > b) - (a < b)


def im_bereich(version: str, bereich: list) -> bool:
    """Liegt die Version sicher im Bereich? Ohne obere Grenze nur bei genau genannter Version."""
    _h, _p, genau, ab_i, ab_e, bis_i, bis_e = (list(bereich) + [""] * 7)[:7]
    v = _teile(version)
    if not v:
        return False
    if not (bis_i or bis_e):
        return bool(_teile(genau)) and genau not in ("*", "-") and _vergleich(v, _teile(genau)) == 0 \
            and not (ab_i or ab_e)
    if ab_i and _vergleich(v, _teile(ab_i)) < 0 or ab_e and _vergleich(v, _teile(ab_e)) <= 0:
        return False
    if bis_i and _vergleich(v, _teile(bis_i)) > 0 or bis_e and _vergleich(v, _teile(bis_e)) >= 0:
        return False
    return True


def kev_treffer(name: str, hersteller: str, version: str, kev: dict | None = None) -> list[dict]:
    """Aktiv angegriffene Lücken, von denen diese installierte Version sicher betroffen ist – neueste zuerst."""
    kev = kev_laden() if kev is None else kev
    if not kev or not name or not version:
        return []
    raus = []
    for cid, e in kev.items():
        for b in e.get("b") or []:
            if len(b) >= 2 and passt(name, hersteller, b[0], b[1]) and im_bereich(version, b):
                behoben = b[6] or ""
                raus.append({"id": cid, "cvss": float(e.get("cvss") or 0.0), "seit": e.get("seit", ""),
                             "massnahme": e.get("massnahme", ""), "behoben_ab": behoben})
                break
    return sorted(raus, key=lambda t: (t["seit"], t["id"]), reverse=True)


def kev_ids() -> set[str]:
    return set(kev_laden())


# ---------------------------------------------------------------- Pakete

def pakete_installiert() -> dict[str, str]:
    from importlib import metadata
    pakete = {}
    for d in metadata.distributions():
        try:
            name = d.metadata["Name"]
        except Exception:
            name = None
        if name:
            pakete[str(name)] = str(d.version)
    return pakete


def pakete_pruefen(pruefen=None, pakete: dict | None = None, jetzt: float | None = None) -> dict:
    """Pakete bei OSV.dev; Schadpakete (MAL-…) getrennt. Ergebnis nach PAKET_DATEI."""
    if pruefen is None:
        import luecken
        pruefen = luecken.pruefen
    pakete = pakete_installiert() if pakete is None else pakete
    funde = []
    for paket, liste in sorted((pruefen(pakete) or {}).items()):
        funde.append({"paket": paket, "version": pakete.get(paket, ""),
                      "ids": [l.kennung for l in liste][:50],
                      "mal": [l.id for l in liste if l.schadcode or str(l.id).startswith("MAL-")][:20]})
    _schreiben(PAKET_DATEI, {"zeit": time.time() if jetzt is None else jetzt, "geprueft": len(pakete),
                             "funde": funde})
    return {"geprueft": len(pakete), "luecken": len(funde), "schadpakete": sum(1 for f in funde if f["mal"])}


def paket_funde() -> list[dict]:
    return list(_lesen(PAKET_DATEI, {}).get("funde") or [])


# ---------------------------------------------------------------- KI-Server

def _text(wert, laenge: int) -> str:
    return _STEUER.sub(" ", str(wert or "")).strip()[:laenge]


def ghsa_aus_github(daten) -> list[dict]:
    """Antwort von /security-advisories -> kompakte Einträge (zurückgezogene fallen weg)."""
    out = []
    for a in daten if isinstance(daten, list) else []:
        if not isinstance(a, dict) or a.get("withdrawn_at") or not str(a.get("ghsa_id") or "").startswith("GHSA-"):
            continue
        betroffen = [v for v in a.get("vulnerabilities") or [] if isinstance(v, dict)]
        try:
            cvss = float((a.get("cvss") or {}).get("score") or 0.0)
        except (TypeError, ValueError, AttributeError):
            cvss = 0.0
        out.append({"id": _text(a["ghsa_id"], 40), "cve": _text(a.get("cve_id"), 30),
                    "schwere": _text(a.get("severity"), 12).lower(), "cvss": cvss,
                    "titel": _text(a.get("summary"), 200), "seit": _text(a.get("published_at"), 10),
                    "bereich": ", ".join(_text(v.get("vulnerable_version_range"), 60) for v in betroffen
                                         if v.get("vulnerable_version_range"))[:200],
                    "behoben": ", ".join(_text(v.get("patched_versions"), 60) for v in betroffen
                                         if v.get("patched_versions"))[:200]})
    return out


def server_aktualisieren(get=None, jetzt: float | None = None) -> dict:
    """Sicherheitsmeldungen aller KI_SERVER holen. Ein Programm, das nicht antwortet, behält den alten Stand."""
    get = get or _get
    jetzt = time.time() if jetzt is None else jetzt
    alt = _lesen(SERVER_DATEI, {}).get("programme") or {}
    programme, fehler = {}, []
    for key, (repo, name) in KI_SERVER.items():
        vorher = alt.get(key) or {}
        try:
            daten = get(GHSA_URL.format(repo=repo))
            if not isinstance(daten, list):            # Fehlerantwort: nie als „keine Meldungen“ zur Basis machen
                raise TypeError("Antwort ist keine Liste")
            liste = ghsa_aus_github(daten)
        except Exception as exc:
            fehler.append(f"{name}: {type(exc).__name__}")
            if vorher:
                programme[key] = vorher
            continue
        basis = vorher.get("basis") if "basis" in vorher else [e["id"] for e in liste]
        programme[key] = {"name": name, "repo": repo, "basis": list(basis), "liste": liste}
    _schreiben(SERVER_DATEI, {"zeit": jetzt, "programme": programme})
    if fehler and len(fehler) == len(KI_SERVER):
        raise OSError("; ".join(fehler))
    return {"programme": len(programme), "luecken": sum(len(p["liste"]) for p in programme.values()),
            "neu": sum(len(server_neu(p)) for p in programme.values())}


def server_neu(programm: dict) -> list[dict]:
    """Seit der Basis dazugekommene Meldungen mit Schwere hoch oder kritisch, neueste zuerst."""
    basis = set(programm.get("basis") or [])
    neu = [e for e in programm.get("liste") or [] if e["id"] not in basis and e.get("schwere") in SERVER_MELDEN]
    return sorted(neu, key=lambda e: e.get("seit") or "", reverse=True)


def server_funde() -> list[dict]:
    """Je Programm mit neuen Meldungen: {"name", "repo", "neu": [...]}."""
    out = []
    for p in (_lesen(SERVER_DATEI, {}).get("programme") or {}).values():
        if isinstance(p, dict) and (neu := server_neu(p)):
            out.append({"name": str(p.get("name") or ""), "repo": str(p.get("repo") or ""), "neu": neu})
    return out


# ---------------------------------------------------------------- Runde

QUELLEN = ("kev", "pakete", "server")


def _offene_quellen(s: dict, jetzt: float) -> set[str]:
    """Quellen, deren letzter Erfolg TAKT_S her ist (ältere Stände kennen nur einen gemeinsamen)."""
    je = s.get("quellen") or dict.fromkeys(QUELLEN, s.get("erfolg"))
    return {q for q in QUELLEN if jetzt - float(je.get(q) or 0) >= TAKT_S}


def faellig(jetzt: float | None = None) -> bool:
    jetzt = time.time() if jetzt is None else jetzt
    s = _lesen(STAND_DATEI, {})
    return bool(_offene_quellen(s, jetzt)) and jetzt - float(s.get("versuch") or 0) >= VERSUCH_S


def runde(get=None, pruefen=None, jetzt: float | None = None, erzwingen: bool = False, pause=time.sleep) -> dict:
    """Einmal am Tag (TAKT_S): KEV aktualisieren, Pakete und KI-Server prüfen. {} wenn nicht fällig. Fehler einer
    Quelle stehen im Ergebnis; die anderen laufen trotzdem, der alte Stand bleibt. Eine gescheiterte Quelle ist nach
    VERSUCH_S allein wieder dran."""
    jetzt = time.time() if jetzt is None else jetzt
    if not erzwingen and not faellig(jetzt):
        return {}
    s = _lesen(STAND_DATEI, {})
    offen = set(QUELLEN) if erzwingen else _offene_quellen(s, jetzt)
    je = dict(s.get("quellen") or dict.fromkeys(QUELLEN, s.get("erfolg") or 0))
    s["versuch"] = jetzt
    _schreiben(STAND_DATEI, s)
    erg: dict = {"zeit": jetzt, "fehler": []}
    for q, name, holen in (("kev", "KEV/NVD", lambda: kev_aktualisieren(get, jetzt, pause=pause)),
                           ("pakete", "Pakete/OSV", lambda: pakete_pruefen(pruefen, jetzt=jetzt)),
                           ("server", "KI-Server/GitHub", lambda: server_aktualisieren(get, jetzt))):
        if q not in offen:
            continue
        try:
            erg[q] = holen()
            je[q] = s["erfolg"] = jetzt
        except Exception as exc:
            erg["fehler"].append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
    s["quellen"] = je
    s["letzte"] = {**{q: w for q, w in (s.get("letzte") or {}).items() if q in QUELLEN and q not in offen}, **erg}
    _schreiben(STAND_DATEI, s)
    return erg


def stand_zeile() -> str:
    """Eine Zeile für den Status der Wache."""
    s = _lesen(STAND_DATEI, {})
    letzte = s.get("letzte") or {}
    if not s.get("erfolg"):
        return "Gefahren-Runde (KEV + Pakete): noch nicht gelaufen" + (
            f" – Fehler: {'; '.join(letzte.get('fehler') or [])}" if letzte.get("fehler") else "")
    teile = [f"Gefahren-Runde: zuletzt {time.strftime('%d.%m. %H:%M', time.localtime(float(s['erfolg'])))}"]
    if (k := letzte.get("kev")):
        teile.append(f"{k.get('cves', 0)} aktiv angegriffene Lücken bekannt (CISA-KEV)")
    if (p := letzte.get("pakete")):
        teile.append(f"{p.get('geprueft', 0)} Python-Pakete geprüft, {p.get('luecken', 0)} mit Lücke, "
                     f"{p.get('schadpakete', 0)} Schadpakete")
    if (sv := letzte.get("server")):
        teile.append(f"{sv.get('programme', 0)} KI-Server beobachtet ({', '.join(n for _r, n in KI_SERVER.values())}), "
                     f"{sv.get('neu', 0)} neue Lücke(n)")
    if letzte.get("fehler"):
        teile.append("Fehler: " + "; ".join(letzte["fehler"]))
    return ", ".join(teile)
