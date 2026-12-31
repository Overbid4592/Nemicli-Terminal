"""ressourcen.py – 🧮 Speicher & Ressourcen: was gerade geladen ist, wer wie viel Speicher belegt, und Freigeben.

Liest nur nach, was die Motoren ohnehin wissen (gguflokal, Bildbeschreiber, Stimme, Krea 2, Bild-Motoren), und
fragt nichts nach, was erst geladen werden müsste. Grafikspeicher je Prozess kommt aus dem Windows-Zähler
„GPU Process Memory“ (debugbericht.prozesse – auch unter WDDM), Arbeitsspeicher aus psutil.
`freigeben` ruft die vorhandenen entladen()-Funktionen; beim nächsten Gebrauch lädt jeder Motor von selbst wieder.
Bilder malt NemiCLI meist in einem eigenen Prozess – der steht dann in der Prozessliste, nicht unter „geladen“.
"""
from __future__ import annotations

import os
import sys

FREIGEBEN = ("chat", "bilder", "beschreiber", "stimme", "gehoer", "alles")
PROZESSE_MAX = 8


def _modul(name: str):
    """Ein Motor-Modul nur, wenn es schon geladen ist – nachsehen soll nichts nachladen."""
    return sys.modules.get(name)


def geladen() -> list[dict]:
    """[{art, name}] der Modelle, die in diesem Prozess gerade im Speicher liegen."""
    raus = []
    if (g := _modul("gguflokal")) is not None and getattr(g, "_motor", None) is not None:
        datei = str(g._motor[0])
        raus.append({"art": "chat", "name": "💬 Chat-Modell", "was": os.path.basename(datei)})
    if (b := _modul("bildbeschreiber")) is not None and b.geladen():
        raus.append({"art": "beschreiber", "name": "👁 Bildbeschreiber", "was": ""})
    if (s := _modul("stimme")) is not None and s.geladen():
        raus.append({"art": "stimme", "name": "🔊 Stimme", "was": ""})
    if (h := _modul("gehoer")) is not None and h.geladen():
        raus.append({"art": "gehoer", "name": "🎤 Zuhören", "was": ""})
    if (k := _modul("krea")) is not None and k.im_ram():
        raus.append({"art": "bilder", "name": "🎨 Krea 2", "was": ", ".join(k.im_ram())})
    if (m := _modul("bildmotoren.gemeinsam")) is not None and m.im_ram():
        raus.append({"art": "bilder", "name": "🖼 Bild-Motor", "was": ", ".join(m.im_ram())})
    return raus


def prozesse() -> list[dict]:
    """[{name, pid, vram_mb, ram_mb, nemicli}] der Prozesse mit Grafikspeicher, größte zuerst, dazu NemiCLI selbst."""
    eigene: set[int] = set()
    ram: dict[int, int] = {}
    try:
        import psutil
        ich = psutil.Process()
        for p in [ich, *ich.children(recursive=True)]:
            try:
                eigene.add(p.pid)
                ram[p.pid] = p.memory_info().rss // (1 << 20)
            except Exception:
                continue
    except Exception:
        eigene.add(os.getpid())
    try:
        import debugbericht
        liste = debugbericht.prozesse()
    except Exception:
        liste = []
    raus = [{"name": name, "pid": pid, "vram_mb": mb, "ram_mb": ram.get(pid), "nemicli": pid in eigene}
            for name, pid, mb in liste]
    gesehen = {e["pid"] for e in raus}
    raus += [{"name": "NemiCLI" if pid == os.getpid() else "NemiCLI (Kind)", "pid": pid, "vram_mb": 0,
              "ram_mb": mb, "nemicli": True} for pid, mb in ram.items() if pid not in gesehen]
    return sorted(raus, key=lambda e: (e["vram_mb"] or 0, e["ram_mb"] or 0), reverse=True)


def geladen_text() -> str:
    eintraege = geladen()
    if not eintraege:
        return "Nichts – kein Modell liegt gerade im Speicher dieses Prozesses."
    return "\n".join(f"{e['name']}" + (f" · {e['was']}" if e["was"] else "") for e in eintraege)


def prozesse_text() -> str:
    zeilen = []
    for e in prozesse()[:PROZESSE_MAX]:
        teile = []
        if e["vram_mb"]:
            teile.append(f"{e['vram_mb'] / 1024:.1f} GB Grafik")
        if e["ram_mb"]:
            teile.append(f"{e['ram_mb'] / 1024:.1f} GB RAM")
        zeilen.append(f"{'⭐ ' if e['nemicli'] else ''}{e['name']} ({e['pid']}): " + " · ".join(teile or ["–"]))
    gesamt = _karte()
    if gesamt:
        zeilen.append(gesamt)
    return "\n".join(zeilen) or "Keine Werte – der Windows-Zähler ist nicht verfügbar."


def _karte() -> str:
    try:
        import cockpit
        g = cockpit.gpu(0)
    except Exception:
        return ""
    if not g:
        return ""
    return (f"Karte {g['name']}: {g['belegt'] / (1 << 30):.1f} von {g['gesamt'] / (1 << 30):.1f} GB belegt "
            "(Windows selbst braucht davon dauerhaft etwas)")


def freigeben(was: str) -> str:
    """Gibt frei, was `was` nennt (FREIGEBEN), und sagt, was es war."""
    if was not in FREIGEBEN:
        raise ValueError(f"unbekannt: {was}")
    vorher = {e["art"] for e in geladen()}
    if was in ("chat", "alles") and (g := _modul("gguflokal")) is not None:
        g.entladen("Ressourcen")
    if was in ("beschreiber", "alles") and (b := _modul("bildbeschreiber")) is not None:
        b.entladen()
    if was in ("stimme", "alles") and (s := _modul("stimme")) is not None:
        s.freigeben()
    if was in ("gehoer", "alles") and (h := _modul("gehoer")) is not None:
        h.freigeben()
    if was in ("bilder", "alles"):
        if (k := _modul("krea")) is not None:
            k.entladen()
        if (m := _modul("bildmotoren")) is not None:
            m.entladen()
    try:
        import gc
        gc.collect()
        if (torch := sys.modules.get("torch")) is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    weg = vorher - {e["art"] for e in geladen()}
    if not vorher or (was != "alles" and was not in vorher):
        return "Da war nichts geladen."
    return "Freigegeben: " + (", ".join(sorted(weg)) if weg else "nichts – noch in Gebrauch, später noch einmal")
