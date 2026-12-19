"""tempotest.py – ⏱ Tempo-Test: dieselben festen Aufgaben an das aktive Chat-Modell, Ergebnis mit Verlauf.

Zwei Aufgaben über die Einzelfrage des Motors (`ask_messages` – der Gesprächsverlauf bleibt unberührt): eine kurze
Antwort (misst das Schreiben) und ein langer fester Text zum Zusammenfassen (misst das Lesen). Der eigene GGUF-Motor
und llama.cpp liefern Lese- und Schreibtempo selbst (`last_stats`); bei anderen Motoren zählt die Gesamtzeit mit
geschätzten Token (4 Zeichen je Token). Während des Tests wird die Grafikkarte über NVML abgetastet (Spitze).

Jede Messung landet mit Grafikkarte, Modell und Version in Debugbericht/tempotest.jsonl. Der Vergleich nennt die
Änderung zur letzten Messung desselben Modells; ab LANGSAMER_AB weniger Schreibtempo steht eine Warnung dabei.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path

DATEI = "tempotest.jsonl"
DATEI_MAX = 1 << 20
LANGSAMER_AB = 0.15
ABTASTEN_S = 0.25
ZEICHEN_JE_TOKEN = 4
SYSTEM = "Antworte knapp auf Deutsch. Benutze keine Werkzeuge."
KURZ = "Nenne in genau drei kurzen Sätzen drei Vorteile von Fahrrädern in der Stadt."
LANG_ZEILEN = 60


def lang_aufgabe() -> str:
    """Ein fester, langer Text (rund 2.000 Token) mit der Bitte um zwei Sätze – immer derselbe."""
    zeilen = [f"Messstation {i}: Am Morgen {5 + i % 9} Grad, mittags {14 + i % 7} Grad, Wind aus "
              f"{('Nord', 'Ost', 'Süd', 'West')[i % 4]} mit {8 + i % 11} km/h, Niederschlag {i % 5} mm, "
              f"Luftfeuchte {55 + i % 30} Prozent, Sichtweite {6 + i % 12} km." for i in range(1, LANG_ZEILEN + 1)]
    return "Hier sind Wetterdaten:\n" + "\n".join(zeilen) + "\n\nFasse die Wetterlage in genau zwei Sätzen zusammen."


def _datei() -> Path:
    import debugbericht
    return debugbericht.ordner() / DATEI


def modell_name(backend) -> str:
    return str(getattr(backend, "model", None) or getattr(backend, "name", None) or type(backend).__name__)


def _motor_statistik(backend) -> dict | None:
    """last_stats des geladenen Motors (eigener GGUF-Motor, llama.cpp) – sonst None."""
    try:
        eng = backend._geladen() if hasattr(backend, "_geladen") else None
        st = dict(getattr(eng, "last_stats", None) or {})
    except Exception:
        return None
    return st if st.get("generated") else None


class _Abtaster:
    """Tastet die Grafikkarte im Hintergrund ab: höchste Belegung und Temperatur während des Tests."""

    def __init__(self):
        self.spitze_mb = 0
        self.temp = 0
        self.karte = ""
        self._halt = threading.Event()
        self._faden = threading.Thread(target=self._lauf, daemon=True)

    def _lauf(self) -> None:
        try:
            import cockpit
        except Exception:
            return
        while not self._halt.is_set():
            g = cockpit.gpu(0)
            if g:
                self.karte = g["name"]
                self.spitze_mb = max(self.spitze_mb, g["belegt"] // (1 << 20))
                self.temp = max(self.temp, g["temp"])
            self._halt.wait(ABTASTEN_S)

    def __enter__(self):
        self._faden.start()
        return self

    def __exit__(self, *_):
        self._halt.set()
        self._faden.join(2)


async def _aufgabe(backend, text: str) -> dict:
    start = time.monotonic()
    antwort = await backend.ask_messages(SYSTEM, [{"role": "user", "content": text}]) or ""
    sekunden = time.monotonic() - start
    st = _motor_statistik(backend)
    werte = {"sekunden": round(sekunden, 2), "zeichen": len(antwort)}
    if st:
        werte.update(lesen_token=int(st.get("prompt_tokens") or 0),
                     lesen_s=round(float(st.get("prefill_seconds") or 0), 3),
                     schreiben_token=int(st.get("generated") or 0),
                     schreiben_s=round(float(st.get("decode_seconds") or 0), 3), genau=True)
    else:
        werte.update(lesen_token=len(text) // ZEICHEN_JE_TOKEN, schreiben_token=len(antwort) // ZEICHEN_JE_TOKEN,
                     genau=False)
    return werte


def _rate(token: int, sekunden: float | None) -> float | None:
    return round(token / sekunden, 1) if token and sekunden and sekunden > 1e-6 else None


async def messen(backend) -> dict:
    """Beide Aufgaben nacheinander; das Ergebnis wird angehängt und mit dem Vergleich zurückgegeben."""
    if backend is None or not hasattr(backend, "ask_messages"):
        raise RuntimeError("Es ist kein Chat-Modell geladen.")
    with _Abtaster() as gpu:
        kurz = await _aufgabe(backend, KURZ)
        lang = await _aufgabe(backend, lang_aufgabe())
    genau = kurz["genau"] and lang["genau"]
    if genau:
        schreiben = _rate(kurz["schreiben_token"], kurz["schreiben_s"])
        lesen = _rate(lang["lesen_token"], lang["lesen_s"])
        erstes = lang["lesen_s"]
    else:
        schreiben = _rate(kurz["schreiben_token"], kurz["sekunden"])
        lesen, erstes = None, None
    try:
        import version
        stand = version.VERSION
    except Exception:
        stand = ""
    ergebnis = {"zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "modell": modell_name(backend),
                "motor": type(backend).__name__, "version": stand, "karte": gpu.karte, "genau": genau,
                "schreiben_tok_s": schreiben, "lesen_tok_s": lesen, "erstes_token_s": erstes,
                "gesamt_s": round(kurz["sekunden"] + lang["sekunden"], 2), "vram_spitze_mb": gpu.spitze_mb or None,
                "temp_spitze": gpu.temp or None, "kurz": kurz, "lang": lang}
    ergebnis["vorher"] = letzte(ergebnis["modell"])
    await asyncio.to_thread(_ablegen, ergebnis)
    return ergebnis


def verlauf() -> list[dict]:
    try:
        zeilen = _datei().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    raus = []
    for z in zeilen:
        try:
            raus.append(json.loads(z))
        except ValueError:
            continue
    return raus


def letzte(modell: str) -> dict | None:
    """Die letzte Messung desselben Modells (ohne ihren eigenen Vergleich)."""
    for e in reversed(verlauf()):
        if e.get("modell") == modell:
            e.pop("vorher", None)
            return e
    return None


def _ablegen(e: dict) -> None:
    pfad = _datei()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if pfad.is_file() and pfad.stat().st_size > DATEI_MAX:          # ältere Hälfte fällt weg
        zeilen = pfad.read_text(encoding="utf-8").splitlines()
        pfad.write_text("\n".join(zeilen[len(zeilen) // 2:]) + "\n", encoding="utf-8")
    ohne = {k: v for k, v in e.items() if k != "vorher"}
    with open(pfad, "a", encoding="utf-8") as f:
        f.write(json.dumps(ohne, ensure_ascii=False) + "\n")


def _aenderung(neu, alt) -> float | None:
    return (neu - alt) / alt if neu and alt else None


def text(e: dict) -> str:
    """Das Ergebnis in wenigen Zeilen, mit dem Vergleich zur letzten Messung desselben Modells."""
    z = [f"⏱ {e['modell']} · {e['gesamt_s']:g} s für beide Aufgaben"]
    if e["schreiben_tok_s"]:
        z.append(f"Schreiben: {e['schreiben_tok_s']:g} Token/s"
                 + ("" if e["genau"] else " (geschätzt, mit Wartezeit)"))
    if e["lesen_tok_s"]:
        z.append(f"Lesen: {e['lesen_tok_s']:g} Token/s · erstes Wort nach {e['erstes_token_s']:g} s "
                 f"({e['lang']['lesen_token']} Token Text)")
    if e["vram_spitze_mb"]:
        z.append(f"Grafikspeicher: Spitze {e['vram_spitze_mb'] / 1024:.1f} GB" +
                 (f" · {e['temp_spitze']} °C" if e["temp_spitze"] else ""))
    alt = e.get("vorher")
    if alt:
        d = _aenderung(e["schreiben_tok_s"], alt.get("schreiben_tok_s"))
        vergleich = f"Letzte Messung {alt.get('zeit', '?')} ({alt.get('version') or '?'})"
        if d is not None:
            vergleich += f": Schreiben {d * 100:+.0f} %"
            if d <= -LANGSAMER_AB:
                vergleich += " ⚠ deutlich langsamer"
        z.append(vergleich)
    else:
        z.append("Erste Messung mit diesem Modell – ab der nächsten steht hier der Vergleich.")
    return "\n".join(z)
