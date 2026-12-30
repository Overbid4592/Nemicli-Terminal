"""Von sich aus: was die Persönlichkeit im freien Moment (Kugel) sagt oder malt, erscheint auch im NemiCLI-Chat.

Die Kugel läuft im Wache-Prozess und hängt Einträge an eine Datei an; das laufende NemiCLI holt sie ab – läuft es
nicht, beim nächsten Start. Dazu die Regel für spontane Runden: ein Bild nur mit eingeschaltetem Guthaben, ohne
fremdes Programm auf der Grafikkarte und mit genug freiem Grafikspeicher, gemessen vor jedem Bild; andere
Grafikkarten-Arbeit (Video, Musik) gar nicht. Lässt sich der Grafikspeicher nicht messen, wird nicht gemalt.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

try:
    from paths import INSTALL as _ORT
except Exception:
    _ORT = Path(__file__).resolve().parents[1]

DATEI = Path(_ORT) / ".nemicli.vonsichaus"
BILD_AB_MB = 5 * 1024             # so viel braucht ein Blick auf den Bildschirm neben einem Spiel
ANTEIL_MAX = 0.75                 # kleinere Karten: höchstens dieser Teil des Grafikspeichers muss frei sein
HOECHSTENS = 20                   # so viele Einträge warten höchstens
ALTER_S = 24 * 3600               # ältere verfallen

_runde = False
_runden_bilder: list[str] = []


def runde(an: bool) -> None:
    """Markiert eine spontane Runde (freier Moment, Ankommen, Musik) – dort gilt die Regel aus bild_erlaubt."""
    global _runde
    _runde = bool(an)
    if _runde:
        _runden_bilder.clear()


def bild_merken(pfad) -> None:
    """Ein in dieser spontanen Runde gemaltes Bild. Nur diese kosten Guthaben: Gleichzeitig kann der Nutzer im
    Terminal malen, dessen Bilder liegen im selben Ordner."""
    if _runde:
        _runden_bilder.append(str(pfad))


def runden_bilder() -> list[str]:
    return list(_runden_bilder)


def in_runde() -> bool:
    return _runde


def _karte() -> dict | None:
    try:
        import cockpit
        g = cockpit.gpu(0.0)
    except Exception:
        return None
    return g if g and g.get("gesamt") else None


def malen_ab_mb() -> int:
    """So viel Grafikspeicher muss für ein Bild von sich aus frei sein (Controllcenter › Guthaben)."""
    import guthaben
    soll = int(guthaben.stand()["frei_gb"] * 1024)
    g = _karte()
    return min(soll, int(int(g["gesamt"]) // 2 ** 20 * ANTEIL_MAX)) if g else soll


def vram_frei_mb() -> int | None:
    """Freier Grafikspeicher der ersten NVIDIA-Karte (NVML, auch unter WDDM) – None, wenn nicht messbar."""
    if (g := _karte()) is None:
        return None
    return max(0, int(g["gesamt"]) - int(g["belegt"])) // 2 ** 20


def _gb(mb: int) -> str:
    return f"{mb / 1024:.1f}".replace(".", ",")


def bild_erlaubt(anzahl: int = 1) -> tuple[bool, str]:
    """(erlaubt, Grund) für `anzahl` Bilder in einer spontanen Runde: nur mit eingeschaltetem Guthaben, solange es reicht und
    kein fremdes Programm die Grafikkarte belegt. Malt die Cloud, braucht es keinen Grafikspeicher."""
    try:
        import guthaben as g
        ok, grund = g.bild_erlaubt()
        if not ok:
            return False, grund
        rest = g.verfuegbar() - (len(_runden_bilder) if _runde else 0)      # abgebucht wird erst nach der Runde
        ab = malen_ab_mb()
    except Exception as e:
        return False, f"das Guthaben lässt sich gerade nicht prüfen ({type(e).__name__})"
    if rest < anzahl:
        return False, (f"das Guthaben reicht nur noch für {rest} Bild{'er' if rest != 1 else ''}" if rest > 0
                       else "das Guthaben für Bilder ist aufgebraucht")
    if _runde and _runden_bilder:          # weiteres Bild: der eigene Bild-Motor liegt noch im Grafikspeicher
        return True, ""
    try:
        import config
        import videobildcloud
        if config.load().get("bild_backend") == "cloud" and videobildcloud.available():
            return True, ""
    except Exception:
        pass
    frei = vram_frei_mb()
    if frei is None:
        return False, "der freie Grafikspeicher lässt sich gerade nicht messen"
    if frei >= ab:
        return True, ""
    return False, f"nur {_gb(frei)} GB Grafikspeicher frei – malen erst ab {_gb(ab)} GB"


def je_runde(guthaben: int) -> int:
    """So viele Bilder sind in einer spontanen Runde höchstens drin."""
    import plan
    return min(max(0, guthaben), plan.KUGEL_MEDIEN)


def hinweis() -> str:
    """Zeile für den Auftrag des freien Moments: darf sie gerade malen?"""
    ok, grund = bild_erlaubt()
    if ok:
        import guthaben
        frei, n = vram_frei_mb() or 0, guthaben.verfuegbar()
        bilder = "ein Bild (bild_malen) geht"
        if (je := je_runde(n)) > 1:
            bilder = f"ein Bild (bild_malen) oder bis zu {je} nacheinander (bild_serie) geht"
        return (f"\nGrafikspeicher: {_gb(frei)} GB frei – {bilder}. Dein Guthaben: noch {n} Bild{'er' if n != 1 else ''} "
                "von dir aus.")
    return f"\nMalen: {grund}. Jetzt kein Bild – sag lieber etwas oder bleib still."


def gemalt(anzahl: int) -> None:
    """Nach einer spontanen Runde: gemalte Bilder vom Guthaben abziehen (nur, wenn es eingeschaltet ist)."""
    if anzahl > 0:
        try:
            import guthaben
            if guthaben.an():
                guthaben.abbuchen(anzahl)
        except Exception:
            pass


def schreiben(name: str, text: str, bilder: list[str] | None = None) -> None:
    """Eintrag anhängen (Wache-Prozess)."""
    text = (text or "").strip()
    bilder = [str(b) for b in bilder or []]
    if not text and not bilder:
        return
    eintrag = {"zeit": time.time(), "name": name, "text": text[:4000], "bilder": bilder[:8]}
    try:
        DATEI.parent.mkdir(parents=True, exist_ok=True)
        with open(DATEI, "a", encoding="utf-8") as f:
            f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
    except OSError:
        pass


def abholen() -> list[dict]:
    """Alle wartenden Einträge (NemiCLI-Prozess) – die Datei wird dabei geleert. Erst umbenennen, dann lesen:
    hängt die Kugel gleichzeitig etwas an, landet es in einer neuen Datei und geht nicht verloren."""
    if not DATEI.exists():
        return []
    zwischen = DATEI.with_name(f"{DATEI.name}.{os.getpid()}")
    try:
        os.replace(DATEI, zwischen)
    except OSError:
        return []                                      # gerade in Benutzung: beim nächsten Mal
    eintraege: list[dict] = []
    try:
        for zeile in zwischen.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(zeile)
            except ValueError:
                continue
            if isinstance(e, dict) and time.time() - float(e.get("zeit") or 0) < ALTER_S:
                eintraege.append(e)
    except OSError:
        pass
    finally:
        try:
            zwischen.unlink()
        except OSError:
            pass
    return eintraege[-HOECHSTENS:]


def kontext(eintraege: list[dict]) -> str:
    """Vorspann für die nächste Nachricht im NemiCLI-Chat: worauf der Nutzer vielleicht antwortet."""
    teile = []
    for e in eintraege:
        uhr = time.strftime("%H:%M", time.localtime(float(e.get("zeit") or 0)))
        was = e.get("text") or ""
        if e.get("bilder"):
            was = (was + " " if was else "") + "(dazu ein Bild: " + ", ".join(Path(b).name for b in e["bilder"]) + ")"
        teile.append(f"um {uhr}: „{was}“")
    if not teile:
        return ""
    return ("[Vorhin hast du dem Nutzer von dir aus geschrieben – " + "; ".join(teile)
            + ". Seine Nachricht kann sich darauf beziehen.]\n\n")
