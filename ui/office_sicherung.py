"""office_sicherung.py – 🛟 Automatisch gesichert: ungespeicherte Dokumente landen alle paar Minuten als Kopie in
<Office-Ordner>/.sicherung/ – Schreiben als .docx, Tabelle als .ods, Malen als .png, dazu eine kleine .json mit Titel
und Original-Pfad. Gespeichert oder sauber geschlossen: die Kopie verschwindet. Bleibt eine übrig (Absturz, Strom
weg), bietet die Startseite sie beim nächsten Öffnen zum Wiederherstellen an. Die Originale werden nie angefasst.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

ORDNER = ".sicherung"
TAKT_S = 120
ENDUNG = {"schreiben": ".docx", "tabelle": ".ods", "malen": ".png"}
MAX_ALTER_TAGE = 30                   # ältere Sicherungen werden beim Start entfernt


def ordner(office: str | Path) -> Path:
    return Path(office) / ORDNER


def _id(seite) -> str:
    if not getattr(seite, "_sicherung_id", None):
        seite._sicherung_id = uuid.uuid4().hex[:16]
    return seite._sicherung_id


def schreiben(seite, office: str | Path) -> Path | None:
    """Ungespeichertes Dokument sichern (gespeichertes: nichts). Gibt den Pfad der Kopie zurück."""
    app = getattr(seite, "app", "")
    if app not in ENDUNG or not seite.ungespeichert():
        return None
    import atomar
    d = ordner(office)
    d.mkdir(parents=True, exist_ok=True)
    ziel = d / f"{_id(seite)}{ENDUNG[app]}"
    if app == "schreiben":
        from buero import ablage
        from office_schreiben import qt_zu_modell
        ablage.text_speichern(ziel, "docx", qt_zu_modell(seite.dokument_zum_sichern()))
    elif app == "tabelle":
        from buero import tabformate
        atomar.bytes_schreiben(str(ziel), tabformate.ods_bytes(seite.modell.mappe))
    else:
        from PySide6.QtCore import QBuffer, QIODevice
        puffer = QBuffer()
        puffer.open(QIODevice.OpenModeFlag.WriteOnly)
        seite.leinwand.mit_herkunft(seite.leinwand.bild).save(puffer, "PNG")
        atomar.bytes_schreiben(str(ziel), bytes(puffer.data()))
    atomar.text_schreiben(ziel.with_suffix(".json"), json.dumps(
        {"app": app, "titel": seite.name(), "pfad": seite.pfad or "", "zeit": time.time(), "datei": ziel.name},
        ensure_ascii=False))
    return ziel


def entfernen(seite, office: str | Path) -> None:
    """Die Kopie eines Dokuments löschen (nach dem Speichern oder sauberen Schließen)."""
    if (sid := getattr(seite, "_sicherung_id", None)):
        for p in ordner(office).glob(f"{sid}.*"):
            p.unlink(missing_ok=True)


def vorhanden(office: str | Path) -> list[dict]:
    """Übrig gebliebene Sicherungen (neueste zuerst): [{app, titel, pfad, zeit, datei: Path}]; sehr alte weg."""
    d = ordner(office)
    raus = []
    for meta in d.glob("*.json") if d.is_dir() else []:
        try:
            e = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        datei = d / str(e.get("datei") or "")
        if not isinstance(e, dict) or e.get("app") not in ENDUNG or datei.parent != d or not datei.is_file():
            continue
        if time.time() - float(e.get("zeit") or 0) > MAX_ALTER_TAGE * 86400:
            verwerfen({"datei": datei})
            continue
        raus.append({**e, "datei": datei})
    return sorted(raus, key=lambda e: -float(e.get("zeit") or 0))


def verwerfen(eintrag: dict) -> None:
    datei = Path(eintrag["datei"])
    datei.unlink(missing_ok=True)
    datei.with_suffix(".json").unlink(missing_ok=True)
