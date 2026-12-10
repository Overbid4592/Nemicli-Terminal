"""
wetter.py - Werkzeug `wetter`: aktuelles Wetter und Vorhersage für einen Ort über Open-Meteo (frei, ohne Schlüssel).

  Ortssuche   geocoding-api.open-meteo.com/v1/search   Name oder Postleitzahl, optional Land
  Vorhersage  api.open-meteo.com/v1/forecast           jetzt + 1–7 Tage, Zeitzone des Orts

open-meteo.com steht in der Allowlist; jeder Abruf läuft über webfetch._check. Ergebnisse sind Fremddaten
(webfetch._untrusted). Ein kurzer Zwischenspeicher schont die freie Schnittstelle.
"""

from __future__ import annotations

import time
from datetime import date

import httpx
import netzhilfe
import webfetch

SUCHE = "https://geocoding-api.open-meteo.com/v1/search"
VORHERSAGE = "https://api.open-meteo.com/v1/forecast"
FRIST_S = 20.0
MAX_BYTES = 1 << 20
MAX_TAGE = 7
_CACHE_S = 600
_CACHE: dict[tuple, tuple[float, str]] = {}
_client = netzhilfe.GeteilterClient(timeout=15.0, headers=webfetch._UA, follow_redirects=False)

# WMO-Wettercodes (Open-Meteo)
WMO = {
    0: "klar", 1: "überwiegend klar", 2: "teils bewölkt", 3: "bedeckt", 45: "Nebel", 48: "Nebel mit Reif",
    51: "leichter Nieselregen", 53: "Nieselregen", 55: "starker Nieselregen",
    56: "leichter gefrierender Nieselregen", 57: "gefrierender Nieselregen",
    61: "leichter Regen", 63: "Regen", 65: "starker Regen", 66: "leichter gefrierender Regen", 67: "gefrierender Regen",
    71: "leichter Schneefall", 73: "Schneefall", 75: "starker Schneefall", 77: "Schneegriesel",
    80: "leichte Regenschauer", 81: "Regenschauer", 82: "heftige Regenschauer",
    85: "leichte Schneeschauer", 86: "Schneeschauer",
    95: "Gewitter", 96: "Gewitter mit leichtem Hagel", 99: "Gewitter mit Hagel",
}
_WOCHENTAG = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def _get(url: str, params: dict) -> dict:
    if (fehler := webfetch._check(url)):
        raise PermissionError(fehler)
    r = netzhilfe.abrufen(_client(), "GET", url, params=params, frist_s=FRIST_S, max_bytes=MAX_BYTES)
    r.raise_for_status()
    d = r.json()
    if not isinstance(d, dict):
        raise ValueError("unerwartete Antwort")
    return d


def _zahl(x, stellen: int = 0) -> str:
    try:
        w = float(x)
    except (TypeError, ValueError):
        return "?"
    s = f"{w:.{stellen}f}"
    if float(s) == 0:
        s = s.lstrip("-")                            # kein „-0“
    return s.replace(".", ",")


def _code(x) -> str:
    try:
        return WMO.get(int(x), f"Wettercode {int(x)}")
    except (TypeError, ValueError):
        return "?"


def ort_finden(ort: str, land: str = "") -> tuple[dict | None, list[dict]]:
    """(bester Treffer, weitere Treffer) der Ortssuche. `land`: ISO-Code (DE, AT …) oder Landesname."""
    land = " ".join((land or "").split())
    params = {"name": ort, "count": 10, "language": "de", "format": "json"}
    if len(land) == 2 and land.isalpha():
        params["countryCode"] = land.upper()
    treffer = [t for t in _get(SUCHE, params).get("results") or [] if isinstance(t, dict)
               and isinstance(t.get("latitude"), (int, float)) and isinstance(t.get("longitude"), (int, float))]
    if land and "countryCode" not in params:
        treffer = [t for t in treffer if str(t.get("country") or "").lower().startswith(land.lower())]
    return (treffer[0] if treffer else None), treffer[1:]


def _ortsname(t: dict) -> str:
    teile = [str(t.get(k) or "").strip() for k in ("name", "admin1", "country")]
    namen = [teile[0]] + [x for x in teile[1:] if x and x != teile[0]]
    return namen[0] + (f" ({', '.join(namen[1:])})" if len(namen) > 1 else "")


def _text(t: dict, d: dict, tage: int) -> str:
    zeilen = [f"Ort: {_ortsname(t)} · {_zahl(t['latitude'], 2)}, {_zahl(t['longitude'], 2)}"
              + (f" · {d.get('timezone')}" if d.get("timezone") else "")]
    j = d.get("current") or {}
    if j:
        zeilen.append(f"Jetzt ({str(j.get('time') or '')[11:16]} Uhr): {_zahl(j.get('temperature_2m'), 1)} °C, "
                      f"gefühlt {_zahl(j.get('apparent_temperature'), 1)} °C, {_code(j.get('weather_code'))}, "
                      f"Wind {_zahl(j.get('wind_speed_10m'))} km/h, Luftfeuchte {_zahl(j.get('relative_humidity_2m'))} %")
    t_ = d.get("daily") or {}
    tage_liste = t_.get("time") or []

    def wert(name: str, i: int):
        reihe = t_.get(name) or []
        return reihe[i] if i < len(reihe) else None

    for i, tag in enumerate(tage_liste[:tage]):
        try:
            dt = date.fromisoformat(str(tag))
            kopf = f"{_WOCHENTAG[dt.weekday()]} {dt.strftime('%d.%m.')}"
        except ValueError:
            kopf = str(tag)
        regen = _zahl(wert("precipitation_sum", i), 1)
        chance = wert("precipitation_probability_max", i)
        zeilen.append(f"{kopf}: {_code(wert('weather_code', i))}, {_zahl(wert('temperature_2m_min', i))} bis "
                      f"{_zahl(wert('temperature_2m_max', i))} °C, Niederschlag {regen} mm"
                      + (f" ({_zahl(chance)} %)" if chance is not None else "")
                      + f", Wind bis {_zahl(wert('wind_speed_10m_max', i))} km/h")
    return "\n".join(zeilen)


def abfrage(ort: str, land: str = "", tage=MAX_TAGE) -> tuple[str, bool]:
    """Werkzeug `wetter`: (Text, geklappt). Der Text ist als Fremddaten gerahmt."""
    ort = " ".join(str(ort or "").split())[:100]
    if len(ort) < 2:
        return "Bitte gib einen Ort oder eine Postleitzahl an (Feld ort).", False
    try:
        n = max(1, min(int(float(tage or MAX_TAGE)), MAX_TAGE))
    except (TypeError, ValueError):
        n = MAX_TAGE
    land = str(land or "")[:60]
    schluessel = (ort.lower(), land.lower(), n)
    if (alt := _CACHE.get(schluessel)) and time.time() - alt[0] <= _CACHE_S:
        return alt[1], True
    try:
        t, weitere = ort_finden(ort, land)
        if t is None:
            return (f"Ort „{ort}“" + (f" in {land}" if land else "") + " nicht gefunden – anders schreiben, "
                    "Postleitzahl mit Land (land: \"DE\") oder einen größeren Ort in der Nähe versuchen.", False)
        d = _get(VORHERSAGE, {
            "latitude": t["latitude"], "longitude": t["longitude"], "timezone": "auto", "forecast_days": n,
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
                     "precipitation_probability_max,wind_speed_10m_max"})
    except PermissionError as e:
        return str(e), False
    except httpx.HTTPStatusError as e:
        return f"Fehler bei Open-Meteo: HTTP {e.response.status_code}", False
    except Exception as e:
        return f"Fehler bei Open-Meteo: {e}", False
    text = _text(t, d, n)
    if weitere:
        text += ("\nAuch gefunden: " + "; ".join(_ortsname(w) for w in weitere[:4])
                 + " – anderer gemeint: genauer angeben (Postleitzahl, land).")
    text = webfetch._untrusted(f"Open-Meteo – Wetter „{ort}“", text, 1)
    _CACHE[schluessel] = (time.time(), text)
    return text, True
