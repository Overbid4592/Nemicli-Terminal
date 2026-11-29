"""
civitai.py - Eine LoRA-Datei bei Civitai nachschlagen: Welche Modellversion hat genau diese SHA-256?

Gefragt wird nur die offizielle Schnittstelle `GET https://civitai.com/api/v1/model-versions/by-hash/<sha256>` –
mit nichts als der Prüfsumme, ohne Konto, ohne Schlüssel, ohne Cookies. Nur auf Klick des Nutzers.
Aus der Antwort kommen nur kurze, schlichte Angaben (Name, Grundmodell, Art, Dateigröße, Ergebnis der Scans,
Auslösewörter); Beschreibungen und Bilder bleiben draußen. Alles ist Text einer fremden Seite: angezeigt, nie
befolgt, und Auslösewörter übernimmt erst der Nutzer selbst (danach prüft sie die Bildsperre bei der Freigabe).
"""
from __future__ import annotations

import re

import netzhilfe

API = "https://civitai.com/api/v1/model-versions/by-hash/"
USER_AGENT = "NemiCLI-LoRA-Pruefung"
FRIST_S = 20.0
MAX_BYTES = 4 << 20
TEXT_MAX = 120
WOERTER_MAX = 12
_SHA = re.compile(r"^[0-9a-fA-F]{64}$")
_CLIENT = netzhilfe.GeteilterClient(headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                                    follow_redirects=False, timeout=FRIST_S)


class CivitaiFehler(RuntimeError):
    """Die Abfrage hat nicht geklappt (Netz, Antwort, Prüfsumme)."""


def _kurz(wert, n: int = TEXT_MAX) -> str:
    """Fremder Text als eine schlichte Zeile: ohne Steuerzeichen und HTML, gekürzt."""
    t = re.sub(r"<[^>]{0,200}>", " ", str(wert or ""))
    t = "".join(c for c in t if c.isprintable())
    return " ".join(t.split())[:n]


def _scan(wert) -> str:
    w = _kurz(wert, 20).lower()
    return {"success": "✅ sauber", "danger": "⛔ Fund", "error": "⚠ Fehler", "pending": "⏳ läuft"}.get(w, w or "–")


def auswerten(daten: dict, sha: str) -> dict:
    """Die Antwort von Civitai auf die Angaben, die NemiCLI zeigt."""
    if not isinstance(daten, dict):
        raise CivitaiFehler("Civitai hat etwas Unerwartetes geantwortet.")
    modell = daten.get("model") if isinstance(daten.get("model"), dict) else {}
    datei = {}
    for f in daten.get("files") or []:
        hashes = f.get("hashes") if isinstance(f, dict) and isinstance(f.get("hashes"), dict) else {}
        if str(hashes.get("SHA256") or "").lower() == sha.lower():
            datei = f
            break
    woerter = [w for w in (_kurz(x, 60) for x in (daten.get("trainedWords") or [])[:WOERTER_MAX]
                           if isinstance(x, str)) if w]
    try:
        groesse = int(float(datei.get("sizeKB") or 0) * 1024)
    except (TypeError, ValueError):
        groesse = 0
    try:
        version_id, modell_id = int(daten.get("id") or 0), int(daten.get("modelId") or 0)
    except (TypeError, ValueError):
        version_id = modell_id = 0
    return {
        "gefunden": True, "modell": _kurz(modell.get("name")), "version": _kurz(daten.get("name")),
        "grundmodell": _kurz(daten.get("baseModel"), 40), "art": _kurz(modell.get("type"), 30),
        "datei": _kurz(datei.get("name")), "groesse": groesse, "passt": bool(datei),
        "pickle": _scan(datei.get("pickleScanResult")), "virus": _scan(datei.get("virusScanResult")),
        "ausloeser": woerter, "version_id": version_id, "modell_id": modell_id,
        "seite": f"https://civitai.com/models/{modell_id}?modelVersionId={version_id}" if modell_id else "",
    }


def pruefen(sha: str, holen=None) -> dict:
    """Angaben zu der Datei mit dieser SHA-256 – {"gefunden": False} wenn Civitai sie nicht kennt."""
    sha = str(sha or "").strip()
    if not _SHA.match(sha):
        raise CivitaiFehler("Ohne gültige SHA-256 lässt sich nichts nachschlagen.")
    if holen is None:
        try:
            r = netzhilfe.abrufen(_CLIENT(), "GET", API + sha.lower(), frist_s=FRIST_S, max_bytes=MAX_BYTES)
        except Exception as e:                     # Netz weg, Frist, zu groß
            raise CivitaiFehler(f"Civitai nicht erreichbar ({type(e).__name__}).") from None
        if r.status_code == 404:
            return {"gefunden": False}
        if r.status_code != 200:
            raise CivitaiFehler(f"Civitai antwortet mit {r.status_code}.")
        try:
            daten = r.json()
        except ValueError:
            raise CivitaiFehler("Civitai hat keine lesbare Antwort geschickt.") from None
    else:
        daten = holen(sha)
        if daten is None:
            return {"gefunden": False}
    return auswerten(daten, sha)
