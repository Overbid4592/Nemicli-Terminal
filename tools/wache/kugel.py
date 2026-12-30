"""Die Schwebekugel: die Persönlichkeit auf dem Desktop, wenn kein Terminal offen ist.

Rahmenloses, durchsichtiges Qt-Fenster, immer oben, verschiebbar (Lage: Wache/kugel.json).
Aussehen: Gesicht rund im Leuchtring, dahinter Glut, ringsum Funken (kugelglanz.py). Ring: Türkis-Lila-Pink ruhig · orange offene Alarme · rot „echt“ ·
dreht sich, solange die Persönlichkeit im Hintergrund arbeitet; dann läuft auch ihr bewegtes Porträt in
Schleife (ohne Porträt schwebt das Bild, mit Lichtschimmer und kreisenden Lichtpunkten). Maus kurz stillhalten oder Klick klappt
die Leiste aus der Kugel (Name, Lage, Eingabe; Rand glüht in den Ringfarben), die Antwort kommt als Blase und mit einer
Lichtwelle um die Kugel; „Verlauf“ öffnet das Chatfenster (Verlauf je
Persönlichkeit in Wache/kugel_verlauf_<name>.json). Dazu Grüße (Wache/gruesse.md, eine Zeile je Gruß; {name},
{nutzer}), freie Momente (/kugel impuls), Ablegen von Dateien, Leben (kugel_leben), Musik
(kugel_musik, klang.py) und Erinnerungen (erinnerungen.py).

An den linken, rechten oder oberen Bildschirmrand gezogen, wird sie zur Randleiste (Gesicht und Knöpfe, randleiste.py);
wegziehen macht sie wieder rund. Dort sitzt auch das Auge (auge.py): Sie sieht nur den Bereich, den der Nutzer wählt.

Alles läuft im GUI-Thread; das Gespräch ist eine Coroutine aus main.py (`chat(text, bilder)`) auf der
asyncio-Schleife des Dienstes – die Antwort kommt über `oberflaeche.im_gui` zurück.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import math
import os
import random
import re
import threading
import time
from datetime import datetime
from pathlib import Path

import shiboken6
from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal,
                            QVariantAnimation)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor, QDesktopServices, QFont, QFontMetricsF,
                           QGuiApplication, QLinearGradient, QMovie, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
                           QTextDocument)
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

import kugelglanz as KG

import taetigkeit

from . import ORDNER
from . import auge as A
from . import lebendig as L
from . import oberflaeche as O
from . import randleiste as R
from . import steuerung
from .oberflaeche import THEME

GRUESSE_DATEI = ORDNER / "gruesse.md"
LAGE_DATEI = ORDNER / "kugel.json"
VERLAUF_DATEI = ORDNER / "kugel_verlauf.json"
ZULETZT_DATEI = ORDNER / "kugel_zuletzt.txt"      # zuletzt aktiv gesehen – überdauert Ausschalten
VERLAUF_MAX = 200            # so viele Einträge zeigt und speichert das Chatfenster
EINLEITUNG = ("Klick auf die Kugel schließt das Fenster. Enter sendet. Hier wird nur gelesen und "
              "geredet – Änderungen am PC machst du im großen NemiCLI.")
GROESSE = 64                 # Durchmesser der Kugel
RAND = 18                    # Platz für den Lichthof rundherum
PANEL_BREITE, PANEL_HOEHE = 420, 580
INHALT_BREITE = PANEL_BREITE - 36        # neben Kartenrand, Seitenrändern und Rollbalken des Verlaufs
FELD_BREITE, FELD_HOEHE = 380, 58   # Leiste an der Kugel
LEISTE_AUF_MS, LEISTE_ZU_MS = 280, 170   # Aus- und Einklappen der Leiste
WELLE_S = 1.1               # so lange läuft eine Lichtwelle von der Kugel nach außen
VERWEILEN_MS = 550           # so lange still über der Kugel, dann geht das Feld auf (Kreisen = Streicheln)
ANTWORT_ZEICHEN = 700        # so viel einer Antwort zeigt die Blase, der Rest steht im Verlauf
BLASE_ANTWORT_S = 30.0
# Leuchtring je Lage (drei Töne, im Kreis verlaufend); beim Arbeiten dreht sich der ruhige Ring
RING_FARBEN = {
    "gruen": ("#22d3ee", "#a855f7", "#ec4899"),
    "gelb":  ("#f59e0b", "#fb923c", "#fbbf24"),
    "rot":   ("#ef4444", "#f43f5e", "#b91c1c"),
    "grau":  ("#6e7681", "#9aa1ad", "#565d68"),
}
WECHSEL_S = 0.45            # so lange blendet ein Bild ins nächste über
DREH_ARBEIT, DREH_RUHE = 200.0, 7.0   # Ring in Grad je Sekunde; dazwischen beschleunigt und bremst er weich
# Bildtakt (ms): wach rund 30 Bilder je Sekunde; schlafend ohne Maus, Arbeit und Film 10; versteckt 4.
FORM_MS = 150                # Takt für den Austausch mit dem Terminal-Fenster
TERMINAL_START_S = 20        # so lange startet ein zweiter Doppelklick kein weiteres Terminal
PULS_MS, PULS_SCHLAF_MS, PULS_VERSTECKT_MS = 33, 100, 250
# Randleiste: Dicke des Fensters, Durchmesser des Gesichts, Tiefe der Leiste in Ruhe und unter der Maus
RAND_DICKE, RAND_KOPF, RAND_TIEFE, RAND_TIEFE_AUF = 72, 42, 46, 56
RAND_KOPFZONE = 82           # Platz fürs Gesicht am Anfang der Leiste
RAND_SCHRITT = R.KNOPF + 5
RAND_LAENGE = RAND_KOPFZONE + RAND_SCHRITT * len(R.KNOEPFE) + 14
RAND_NAH = 12                # so nah an der Bildschirmkante dockt sie beim Loslassen an
RAND_LOS = 110               # so weit weg von der Kante löst sie sich wieder
RAND_AUF_MS = 520
SCHWEBEN_S = 7.0            # ein Zug des sanften Schwebens im Standbild beim Arbeiten
SCHIMMER_S, SCHIMMER_LAUF_S = 3.6, 1.3   # alle 3,6 s zieht ein Lichtschimmer 1,3 s lang übers Gesicht
FILM_SUCHE_S = 30.0         # so lange gilt die Suche nach dem bewegten Porträt

# Ältere Vorgaben, die in angelegten gruesse.md stehen geblieben sind -> heutige Fassung
ALTE_GRUESSE = {"Kurz gemeldet: nichts Auffälliges. 🌙": "Kurz gemeldet: nichts Auffälliges. 🛡"}

VORGABE_GRUESSE = [
    "Hey {nutzer} 🙂 alles ruhig hier.",
    "Ich bin da. Alles ok bei dir?",
    "Kurz gemeldet: nichts Auffälliges. 🛡",
    "Hey {nutzer} – {name} hier. Alles im grünen Bereich.",
    "Nur ein Hallo. Ich passe auf. 🙂",
    "Alles gut. Wenn du mich brauchst: einmal klicken.",
]

# (Kern, Glanz) je Lage – dieselben Töne wie das Schild im Tray
FARBEN = {
    "gruen": ((63, 185, 80), (160, 255, 170)),
    "gelb":  ((210, 153, 34), (255, 220, 130)),
    "rot":   ((229, 72, 77), (255, 170, 170)),
    "grau":  ((110, 118, 129), (190, 195, 205)),
}


def _rollen_schrift(rolle: str) -> QFont:
    """Schrift der Sprechblasen: „ki“ oder „du“ in der Größe von /schriftgröße."""
    f = QFont(QApplication.font())
    try:
        import design
        f.setPixelSize(design.px(rolle))
    except Exception:
        pass
    return f


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)


def _misch(a, b, t: float):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _qc(rgb, alpha: int = 255) -> QColor:
    return QColor(*(max(0, min(255, int(v))) for v in rgb), alpha)


def gruesse(name: str, nutzer: str) -> list[str]:
    zeilen: list[str] = []
    try:
        if GRUESSE_DATEI.exists():
            for z in GRUESSE_DATEI.read_text(encoding="utf-8").splitlines():
                z = z.strip().lstrip("-•* ").strip()
                if z and not z.startswith("#"):
                    zeilen.append(ALTE_GRUESSE.get(z, z))
    except OSError:
        pass
    if not zeilen:
        zeilen = list(VORGABE_GRUESSE)
        try:
            GRUESSE_DATEI.parent.mkdir(parents=True, exist_ok=True)
            GRUESSE_DATEI.write_text(
                "# Grüße der Kugel – eine Zeile je Gruß. {name} = du, {nutzer} = der Nutzer.\n"
                "# Die Persönlichkeit darf diese Datei selbst neu schreiben.\n\n"
                + "\n".join(zeilen) + "\n", encoding="utf-8")
        except OSError:
            pass
    return [z.replace("{name}", name).replace("{nutzer}", nutzer) for z in zeilen]


def vollbild() -> bool:
    """Läuft ein Vollbild-Programm (Spiel, Präsentation) oder ist niemand da (Sperre)?"""
    try:
        import ctypes
        z = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(z)) == 0:
            return z.value in (1, 2, 3, 4)     # nicht da · beschäftigt · D3D-Vollbild · Präsentation
    except Exception:
        pass
    return False


def impuls_an() -> bool:
    try:
        import config
        return bool(config.load().get("kugel_impuls", False))
    except Exception:
        return False


def schalter(name: str, vorgabe: bool = True) -> bool:
    """Ein- und Ausschalter der Kugel aus der Config (kugel_leben, kugel_musik)."""
    try:
        import config
        return bool(config.load().get(name, vorgabe))
    except Exception:
        return vorgabe


SCHLAF_AB_S = 10 * 60          # so lange ohne Eingabe, dann schläft die Kugel sichtbar
AUSFLUG_ALLE_MIN = (25, 60)    # Abstand zwischen zwei Ausflügen (Minuten, zufällig)
AUSFLUG_DAUER_S = (120, 360)   # so lange bleibt sie unterwegs
MUSIK_AB_S = 120               # so lange Musik am Stück, dann darf sie etwas dazu sagen
MUSIK_PAUSE_MIN = (40, 90)     # Abstand zwischen zwei Musik-Momenten
ANKUENDIGUNG_S = 2.0           # Ring dreht sich, bevor eine Blase erscheint
BILD_ENDUNGEN = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
_BILD_PFAD = re.compile(r"[A-Za-z]:\\[^\n\r\"'<>|*?]+?\.(?:png|jpe?g|webp)", re.IGNORECASE)


def bilder_aus(text: str, hoechstens: int = 8) -> list[Path]:
    """Vorhandene Bilddateien, deren Pfad in einem Ergebnistext steht (Videos zählen nicht)."""
    out: list[Path] = []
    for m in _BILD_PFAD.finditer(text or ""):
        p = Path(m.group(0).strip())
        if p not in out and p.is_file():
            out.append(p)
    return out[-hoechstens:]


def kante_position(fenster: tuple[int, int, int, int], breite: int, hoehe: int,
                   schirm: tuple[int, int, int, int], anteil: float) -> tuple[int, int] | None:
    """Wohin sich die Kugel setzt, damit sie auf der Oberkante eines Fensters sitzt.
    fenster/schirm = (links, oben, rechts, unten), breite/hoehe = Kugelfenster samt Rand,
    anteil = 0 … 1 (Stelle entlang der Kante, links von den Fenster-Knöpfen). None = passt nicht."""
    l, o, r, u = fenster
    sl, so, sr, su = schirm
    if r - l < 320 or u - o < 200:
        return None
    y = o + 2 - hoehe + RAND                     # Kugel-Unterkante liegt auf der Fensterkante
    if y < so:
        return None                              # Fenster ganz oben: kein Platz darüber
    x = int(l + (r - l) * (0.12 + 0.45 * anteil) - breite / 2)
    return max(sl, min(x, sr - breite)), y


def musik_text(name: str, quelle: str, titel: str) -> str:
    jetzt = datetime.now()
    return MUSIK_TEXT.format(zeit=jetzt.strftime("%H:%M"), tag=_TAGE[jetzt.weekday()],
                             tageszeit=tageszeit(jetzt.hour), quelle=quelle, titel=titel) + _bilder_zeile(name)


def _schirme_nativ() -> list[tuple]:
    """(Ursprung, Skalierung, logische Geometrie) je Bildschirm – zum Umrechnen von Windows-Pixeln."""
    out = []
    for sc in QGuiApplication.screens():
        g = sc.geometry()
        out.append((g.topLeft(), sc.devicePixelRatio() or 1.0, g))
    return out


def _logisch(x: int, y: int) -> QPoint:
    """Windows-Pixel (GetWindowRect) → Qt-Koordinaten. Qt behält je Bildschirm den Ursprung
    und teilt den Rest durch die Skalierung."""
    schirme = _schirme_nativ()
    # Erst innen (Kante gehört zum Nachbarschirm), dann mit Kante: die rechte/untere Kante eines Fensters
    # am Bildschirmrand liegt genau auf dem Ende des Schirms und braucht dieselbe Skalierung.
    for mit_kante in (False, True):
        for ursprung, dpr, g in schirme:
            rechts, unten = ursprung.x() + g.width() * dpr, ursprung.y() + g.height() * dpr
            if (ursprung.x() <= x and (x <= rechts if mit_kante else x < rechts)
                    and ursprung.y() <= y and (y <= unten if mit_kante else y < unten)):
                return QPoint(int(ursprung.x() + (x - ursprung.x()) / dpr),
                              int(ursprung.y() + (y - ursprung.y()) / dpr))
    return QPoint(x, y)


def vordergrund_fenster(eigene: set[int]) -> tuple[int, tuple[int, int, int, int]] | None:
    """(Handle, Rechteck in Qt-Koordinaten) des aktiven Fensters – nicht maximiert, nicht minimiert,
    nicht Desktop oder Taskleiste, nicht die Kugel selbst. Sonst None."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd in eigene or user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
            return None
        klasse = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, klasse, 64)
        if klasse.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return None
        rect = (ctypes.c_long * 4)()
        # sichtbarer Rahmen ohne unsichtbaren Schattenrand (DWMWA_EXTENDED_FRAME_BOUNDS)
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return None
        a, b = _logisch(rect[0], rect[1]), _logisch(rect[2], rect[3])
        return int(hwnd), (a.x(), a.y(), b.x(), b.y())
    except Exception:
        return None


def fenster_rechteck(hwnd: int) -> tuple[int, int, int, int] | None:
    """Rechteck eines Fensters (Qt-Koordinaten) – None, wenn es weg, minimiert oder maximiert ist."""
    try:
        user32 = ctypes.windll.user32
        if not user32.IsWindow(hwnd) or user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
            return None
        rect = (ctypes.c_long * 4)()
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return None
        a, b = _logisch(rect[0], rect[1]), _logisch(rect[2], rect[3])
        return a.x(), a.y(), b.x(), b.y()
    except Exception:
        return None


def ankommen_an() -> bool:
    try:
        import config
        return bool(config.load().get("kugel_ankommen", True))
    except Exception:
        return True


ANKOMMEN_AB_S = 3 * 3600      # so lange ohne Eingabe (oder im Standby), dann gilt die Rückkehr als Ankommen


def zuletzt_lesen() -> float | None:
    try:
        return float(ZULETZT_DATEI.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def zuletzt_schreiben(zeit: float) -> None:
    try:
        ZULETZT_DATEI.write_text(f"{zeit:.0f}", encoding="utf-8")
    except OSError:
        pass


def leerlauf_s() -> float:
    """Sekunden seit der letzten Maus- oder Tastatureingabe (GetLastInputInfo)."""
    try:
        import ctypes

        class _Info(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        info = _Info()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 0.0


def tageszeit(stunde: int) -> str:
    if 5 <= stunde < 11:
        return "Morgen"
    if 11 <= stunde < 14:
        return "Mittag"
    if 14 <= stunde < 18:
        return "Nachmittag"
    if 18 <= stunde < 23:
        return "Abend"
    return "Nacht"


def _dauer_text(sek: float) -> str:
    stunden = sek / 3600
    return f"{stunden:.0f} Stunden" if stunden < 48 else f"{stunden / 24:.0f} Tage"


ANKOMMEN_TEXT = (
    "[Ankommen · {zeit} · {tag} · {tageszeit}] Der Nutzer ist gerade an den Rechner zurückgekommen – "
    "er war etwa {weg} weg. Niemand hat dich angesprochen; du darfst ihn von dir aus begrüßen "
    "(deine Antwort erscheint als Sprechblase an der Kugel, höchstens zwei kurze Sätze), ein Bild "
    "malen, dein Kugel-Bild wechseln – oder still bleiben. Was zuletzt war, steht in deinem Tagebuch.\n"
    "Die Tageszeit ist nur eine Angabe: Schließ daraus nicht, dass er müde ist, und wünsch keine gute Nacht.\n"
    "Sag nur, was dir wirklich einfällt – keine Floskel. Willst du nichts tun, antworte genau: (still)"
)


def ankommen_text(name: str, weg_s: float) -> str:
    jetzt = datetime.now()
    text = ANKOMMEN_TEXT.format(zeit=jetzt.strftime("%H:%M"), tag=_TAGE[jetzt.weekday()],
                                tageszeit=tageszeit(jetzt.hour), weg=_dauer_text(weg_s))
    return text + _bilder_zeile(name)


IMPULS_TEXT = (
    "[Freier Moment · {zeit} · {tag} · {tageszeit}] Niemand hat dich gerade angesprochen. Du hast einen Moment "
    "für dich und darfst von dir aus etwas tun – oder nichts.\n"
    "Möglich: dem Nutzer etwas sagen (deine Antwort erscheint als Sprechblase an der Kugel, höchstens "
    "zwei kurze Sätze) · ein Bild malen (bild_malen) · dein Kugel-Bild wechseln (kugel mit stimmung) · "
    "den Bildschirm ansehen (bildschirm_ansehen), wenn du wissen willst, was gerade los ist.\n"
    "Die Tageszeit ist nur eine Angabe: Schließ daraus nicht, dass der Nutzer müde ist, und wünsch keine gute Nacht.\n"
    "Sag nur, was dir wirklich einfällt – keine Floskel, nichts, was du heute schon gesagt hast. "
    "Willst du nichts tun, antworte genau: (still)"
)
_TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
UEBERRASCHUNG_TEXT = (
    "[Überraschung · {zeit} · {tag} · {tageszeit}] Der Nutzer hat dir Guthaben gegeben: Du darfst ihm von dir aus "
    "Bilder malen, noch {anzahl}. Jetzt ist ein guter Moment dafür.\n"
    "Überleg dir, womit du ihm eine Freude machst: Such in deinem Gedächtnis (gedaechtnis_suchen) nach dem, was er "
    "dir erzählt hat, was er mag, was ihn gerade beschäftigt, und nach deinen Notizen zu früheren Überraschungen – "
    "wie er darauf reagiert hat und was du schon gemalt hast. Nimm etwas Neues, nichts, was du schon gemalt hast.\n"
    "{malen} Deine Antwort erscheint mit dem Bild als Sprechblase an der Kugel: ein, "
    "zwei Sätze in deinem Ton, warum du an ihn gedacht hast. Merk dir danach kurz (merken), was du gemalt hast und "
    "warum. Fällt dir nichts ein, das passt, antworte genau: (still)"
)
GUTHABEN_PRUEFEN_S = 60          # so oft wird geschaut, ob die Grafikkarte frei ist, solange ein Bild ansteht


def _bilder_zeile(name: str) -> str:
    try:
        import kugelmotive
        da = [k for k in steuerung.bilder(name) if k]
        if da:
            eigene = kugelmotive.eigene_namen(name)
            return ("\nDeine Kugel-Bilder (stimmung): "
                    + ", ".join(eigene.get(k) or kugelmotive.MOTIVE.get(k, (k, ""))[0] for k in sorted(da)))
    except Exception:
        pass
    return ""


MUSIK_TEXT = (
    "[Musik · {zeit} · {tag} · {tageszeit}] Beim Nutzer läuft gerade Musik – {quelle}: „{titel}“. Niemand hat "
    "dich angesprochen. Du darfst kurz etwas dazu sagen (deine Antwort erscheint als Sprechblase an der Kugel, "
    "ein kurzer Satz; nicht laut vorlesen, die Musik läuft), dir merken, was er gern hört (merken), dein "
    "Kugel-Bild wechseln (kugel mit stimmung) – oder still bleiben. Kennst du das Stück nicht, erfinde nichts "
    "darüber. Willst du nichts tun, antworte genau: (still)"
)


def impuls_text(name: str) -> str:
    jetzt = datetime.now()
    return IMPULS_TEXT.format(zeit=jetzt.strftime("%H:%M"), tag=_TAGE[jetzt.weekday()],
                              tageszeit=tageszeit(jetzt.hour)) + _bilder_zeile(name)


NICHT_DA_S = 120                 # so lange ohne Maus/Tastatur: zusätzlich ein Hinweis neben der Uhr


def _spontan(an: bool) -> None:
    try:
        import vonsichaus
        vonsichaus.runde(an)
    except ImportError:
        pass


def ueberraschung_text(name: str, anzahl: int) -> str:
    jetzt = datetime.now()
    import vonsichaus
    je = vonsichaus.je_runde(anzahl)
    malen = "Dann mal genau ein Bild (bild_malen)." if je < 2 else (
        f"Dann mal ein Bild (bild_malen) – oder, wenn deine Idee als kleine Reihe schöner ist, bis zu {je} nacheinander "
        "(ein einziger Aufruf bild_serie). Jedes kostet eins vom Guthaben.")
    return UEBERRASCHUNG_TEXT.format(zeit=jetzt.strftime("%H:%M"), tag=_TAGE[jetzt.weekday()], malen=malen,
                                     tageszeit=tageszeit(jetzt.hour), anzahl=anzahl) + _bilder_zeile(name)


def _guthaben():
    try:
        import guthaben
        return guthaben
    except ImportError:
        return None


def _bilder_ziffer() -> str:
    import plan
    return taetigkeit.bilder_text(plan.medien_gesamt())


def _vordergrund_erlauben(pid: int) -> None:
    """Der Klick galt der Kugel: Windows lässt danach nur mit dieser Erlaubnis das andere Programm nach vorn."""
    try:
        import ctypes
        ctypes.WinDLL("user32").AllowSetForegroundWindow(pid)
    except (AttributeError, OSError):
        pass


def _terminal_offen() -> bool:
    try:
        import kontextmenue
        return kontextmenue.nemicli_laeuft()
    except Exception:
        return False


def _gemalt(anzahl: int) -> None:
    try:
        import vonsichaus
        vonsichaus.gemalt(anzahl)
    except ImportError:
        pass


def _vram_zeile() -> str:
    try:
        import vonsichaus
        return vonsichaus.hinweis()
    except ImportError:
        return ""


def _im_chat_zeigen(name: str, text: str, bilder: list) -> None:
    """Auch im NemiCLI-Chat zeigen (holt das laufende NemiCLI ab, sonst der nächste Start)."""
    try:
        import vonsichaus
        vonsichaus.schreiben(name, text, [str(b) for b in bilder])
    except Exception:
        pass


def still(antwort: str) -> bool:
    return antwort.strip().strip("()[]. *_").lower() in ("", "still")


def _verlauf_datei(name: str) -> Path:
    slug = "".join(c for c in name.lower() if c.isalnum())
    return VERLAUF_DATEI.with_name(f"{VERLAUF_DATEI.stem}_{slug}{VERLAUF_DATEI.suffix}") if slug else VERLAUF_DATEI


def verlauf_laden(name: str = "") -> list[dict]:
    """Verlauf des Chatfensters – je Persönlichkeit. Der frühere gemeinsame Verlauf geht an die
    Persönlichkeit, die ihn zuerst lädt (die aktive beim ersten Start nach dem Umstieg)."""
    datei = _verlauf_datei(name)
    if datei != VERLAUF_DATEI and not datei.exists() and VERLAUF_DATEI.exists():
        try:
            VERLAUF_DATEI.replace(datei)
        except OSError:
            pass
    try:
        d = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in d if isinstance(e, dict)][-VERLAUF_MAX:] if isinstance(d, list) else []


def verlauf_speichern(eintraege: list[dict], name: str = "") -> None:
    datei = _verlauf_datei(name)
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(json.dumps(eintraege[-VERLAUF_MAX:], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _ergebnis(erg) -> tuple[str, list, str]:
    """Antwort der Chat-Coroutine: (antwort, bilder) oder (antwort, bilder, todo_text)."""
    antwort, bilder = erg[0], erg[1]
    return antwort, bilder, (erg[2] or "") if len(erg) > 2 else ""


def _weg(item) -> None:
    """Layout-Eintrag samt Inhalt entfernen."""
    if (w := item.widget()) is not None:
        w.hide(); w.setParent(None); w.deleteLater()        # sofort raus, gelöscht wird später
    elif item.layout() is not None:
        lay = item.layout()
        while lay.count():
            _weg(lay.takeAt(0))
        lay.deleteLater()


def _nativ(p: QPoint) -> tuple[int, int]:
    """Qt-Koordinaten → Windows-Pixel (Umkehrung von _logisch)."""
    for ursprung, dpr, g in _schirme_nativ():
        if g.contains(p):
            return (round(ursprung.x() + (p.x() - ursprung.x()) * dpr),
                    round(ursprung.y() + (p.y() - ursprung.y()) * dpr))
    return p.x(), p.y()


def _logisch_rechteck(r) -> QRect:
    """Windows-Rechteck (links, oben, rechts, unten) → QRect."""
    a, b = _logisch(r[0], r[1]), _logisch(r[2] - 1, r[3] - 1)
    return QRect(a, b)


def _schirm(punkt: QPoint):
    """Der Bildschirm, auf dem ein Punkt liegt – sonst der Hauptbildschirm."""
    s = QGuiApplication.screenAt(punkt) or QGuiApplication.primaryScreen()
    return s.availableGeometry()


# ================================================================ Die Kugel

class _Kugelfenster(QWidget):
    """Rahmenlos, durchsichtig, immer oben. Malt die Kugel und meldet Klick/Ziehen."""

    geklickt = Signal()
    doppelt = Signal()                              # Doppelklick: zum Terminal werden
    gezogen = Signal()
    abgelegt = Signal(list)                         # Dateien wurden auf die Kugel gezogen
    gestreichelt = Signal()
    gestupst = Signal()                             # Rechtsklick
    beruehrt = Signal(str)                          # sanft · schwindelig (lebendig.Beruehrung)
    verweilt = Signal()                             # Maus ruht kurz auf der Kugel
    verlassen = Signal()
    knopf = Signal(str)                             # Randleiste: Name aus randleiste.KNOEPFE oder "auge_zu"

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.schlaeft = False
        self.ablage = False                         # etwas wird gerade über die Kugel gezogen
        self._herzen: list[tuple[float, float]] = []
        self._streichel = [0.0, 0.0]                # [Weg in px, Beginn]
        self._maus: QPoint | None = None
        self._gestreichelt = 0.0
        self.groesse = GROESSE
        self.setFixedSize(GROESSE + 2 * RAND, GROESSE + 2 * RAND)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("")
        self.farbe = "gruen"
        self.phase = 0.0
        self.beschaeftigt = False
        self.schwebt = False                        # Maus drüber
        self._hebung = 0.0                          # 0 … 1, weich
        self._druck: QPoint | None = None
        self._druck_punkt = QPoint()                # Mausposition beim Drücken
        self._bewegt = False
        self.bild: QPixmap | None = None            # statt der Kugel: das Bild der Persönlichkeit
        self._bewegung = ""                         # huepfen · wackeln · nicken
        self._bewegung_start = 0.0
        self._film: QMovie | None = None            # bewegtes Porträt (portraet_bewegen), rund gezeigt
        self._film_rest = 0
        self._film_fertig = None
        self._film_rund = True                      # False: freigestellte Figur ohne Kreis
        self._film_ton = False                      # spielt eine Tonspur dazu
        self._schleife = False                      # der Film läuft, solange sie arbeitet
        self._winkel = 0.0                          # Ring in Grad
        self._dreh = DREH_RUHE                      # Grad je Sekunde, gleitet zum Ziel
        self.arbeit = 0.0                           # 0 … 1: blendet Schweben, Schimmer und Lichtpunkte ein
        self.funken_zeit = 0.0                      # Uhr der Funken: läuft beim Arbeiten schneller
        self._zuletzt = time.monotonic()
        self._rund = False
        self._alt_bild: QPixmap | None = None       # weicher Übergang: das vorige Bild blendet aus
        self._wechsel = 0.0
        self.blick_an = False                       # zum Mauszeiger neigen (Desktop-Leben)
        self._blick = [0.0, 0.0]                    # [Neigung in Grad, Versatz in px], weich
        self.atem = 1.0                             # Atemtempo nach Tageszeit
        self._beruehrung = L.Beruehrung()
        self._funken: list[tuple[float, float]] = []   # Sternchen, wenn ihr schwindelig ist
        self._wellen: list[float] = []              # Lichtwellen (Startzeit): Antwort da, Leiste geht auf
        self.buchstabe = "N"                        # ohne Bild: Anfangsbuchstabe im Kreis
        self._skaliert: tuple[int, int, QPixmap] | None = None   # (cacheKey, Größe, Bild) fürs runde Bild
        self._verweil = QTimer(self)
        self._verweil.setSingleShot(True)
        self._verweil.setInterval(VERWEILEN_MS)
        self._verweil.timeout.connect(self._verweilen)
        self.rand = ""                              # angedockt: links · rechts · oben
        self.dehnung = 0.0                          # 0 … 1: die Leiste wächst aus dem Gesicht
        self._breit = 0.0                           # 0 … 1: Maus darüber, die Leiste kommt weiter heraus
        self._groesse_frei = GROESSE                # Größe als Kugel, gilt nach dem Ablösen wieder
        self._nah = False                           # beim Ziehen: Loslassen würde andocken
        self._dehnen = QVariantAnimation(self)
        self._dehnen.setDuration(RAND_AUF_MS)
        self._dehnen.setStartValue(0.0)
        self._dehnen.setEndValue(1.0)
        self._dehnen.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._dehnen.valueChanged.connect(self._dehnung_setzen)
        self.knoepfe: dict[str, R.Knopf] = {}
        for name, zeichen, tipp in R.KNOEPFE:
            k = R.Knopf(name, zeichen, tipp, self)
            k.clicked.connect(lambda _an=False, n=name: self.knopf.emit(n))
            if name == "auge":
                k.lang.connect(lambda: self.knopf.emit("auge_zu"))
            k.hide()
            self.knoepfe[name] = k

    # --- Randleiste
    def kopf(self) -> QPointF:
        """Mitte des Gesichts im Fenster."""
        if not self.rand:
            return QPointF(self.width() / 2, self.height() / 2)
        quer = RAND_DICKE - 34 if self.rand == "rechts" else 34
        return QPointF(quer, 41) if self.rand != "oben" else QPointF(41, quer)

    def kopf_feld(self) -> QRect:
        """Das Gesicht samt Lichthof auf dem Bildschirm – daran richten sich Leiste, Blase und Chatfenster aus."""
        if not self.rand:
            return self.geometry()
        m, h = self.mapToGlobal(self.kopf().toPoint()), self.groesse // 2 + RAND
        return QRect(m.x() - h, m.y() - h, 2 * h, 2 * h)

    def _im_kopf(self, punkt: QPointF) -> bool:
        d = punkt - self.kopf()
        return not self.rand or math.hypot(d.x(), d.y()) <= self.groesse / 2 + 6

    def rand_treffer(self, maus: QPoint | None = None) -> str:
        """An welchem Bildschirmrand die freie Kugel gerade liegt – leer, wenn an keinem."""
        m, r = self.geometry().center(), self.groesse / 2
        g = _schirm(m)
        abstand = {"links": m.x() - r - g.left(), "rechts": g.right() - m.x() - r, "oben": m.y() - r - g.top()}
        if maus is not None:                        # weiter als bis zur Kante kommt die Maus nicht
            s = R.schirm_bei(maus)
            for seite, weg in (("links", maus.x() - s.left()), ("rechts", s.right() - maus.x()),
                               ("oben", maus.y() - s.top())):
                if weg <= 3:
                    abstand[seite] = min(abstand[seite], 0)
        seite = min(abstand, key=abstand.get)
        return seite if abstand[seite] <= RAND_NAH else ""

    def andocken(self, rand: str, entlang: int | None = None, animiert: bool = True) -> None:
        """Zur Leiste am Rand werden; `entlang`: Stelle des Gesichts auf der Kante (Bildschirm-Koordinate)."""
        m = self.geometry().center()
        g = _schirm(m)
        if entlang is None:
            entlang = m.x() if rand == "oben" else m.y()
        if not self.rand:
            self._groesse_frei = self.groesse
        self.rand, self._nah = rand, False
        self.groesse = RAND_KOPF
        self._skaliert = None
        lang = min(RAND_LAENGE, (g.width() if rand == "oben" else g.height()))
        self.setFixedSize(*((lang, RAND_DICKE) if rand == "oben" else (RAND_DICKE, lang)))
        self._an_kante(g, entlang - 41)
        for i, k in enumerate(self.knoepfe.values()):
            laengs = RAND_KOPFZONE + i * RAND_SCHRITT
            quer = RAND_DICKE - R.KNOPF - 5 if rand == "rechts" else 5
            k.move(*((laengs, quer) if rand == "oben" else (quer, laengs)))
            k.show()
        self._dehnen.stop()
        if animiert:
            self.welle()
            self._dehnen.start()
        else:
            self._dehnung_setzen(1.0)

    def _an_kante(self, g: QRect, anfang: int) -> None:
        if self.rand == "oben":
            x = max(g.left(), min(anfang, g.right() + 1 - self.width()))
            self.move(x, g.top())
        else:
            y = max(g.top(), min(anfang, g.bottom() + 1 - self.height()))
            self.move(g.left() if self.rand == "links" else g.right() + 1 - self.width(), y)

    def an_kante_halten(self) -> None:
        """Auflösung oder Taskleiste geändert: zurück an die Kante."""
        if self.rand and self._druck is None:
            ecke = self.pos()
            self._an_kante(_schirm(self.geometry().center()), ecke.x() if self.rand == "oben" else ecke.y())

    def abloesen(self, mitte: QPoint | None = None) -> None:
        """Wieder die runde Kugel, mit der Mitte an `mitte`."""
        if not self.rand:
            return
        mitte = mitte or self.mapToGlobal(self.kopf().toPoint())
        self._dehnen.stop()
        self.rand, self.dehnung = "", 0.0
        for k in self.knoepfe.values():
            k.hide()
        self.groesse = self._groesse_frei
        self._skaliert = None
        self.setFixedSize(self.groesse + 2 * RAND, self.groesse + 2 * RAND)
        self.move(mitte.x() - self.width() // 2, mitte.y() - self.height() // 2)
        self.update()

    def _dehnung_setzen(self, wert) -> None:
        self.dehnung = max(0.0, min(1.0, float(wert)))
        ende = self.dehnung * RAND_LAENGE
        for i, k in enumerate(self.knoepfe.values()):       # jeder Knopf erscheint, wenn die Leiste ihn erreicht
            k.deckung = max(0.0, min(1.0, (ende - RAND_KOPFZONE - i * RAND_SCHRITT) / RAND_SCHRITT))
        self.update()

    def _leiste_malen(self, p: QPainter) -> None:
        """Die Leiste hinter dem Gesicht: an der Kante gerade, innen rund, der Rand im fließenden Ringverlauf."""
        tiefe = RAND_TIEFE + (RAND_TIEFE_AUF - RAND_TIEFE) * self._breit
        voll = self.width() if self.rand == "oben" else self.height()
        lang = RAND_KOPFZONE * 0.7 + (voll - 3 - RAND_KOPFZONE * 0.7) * self.dehnung
        rund = 22.0
        if self.rand == "rechts":                   # über die Kante hinaus: dort schneidet das Fenster ab
            r = QRectF(RAND_DICKE - tiefe, 1.5, tiefe + rund + 4, lang)
        elif self.rand == "links":
            r = QRectF(-rund - 4, 1.5, tiefe + rund + 4, lang)
        else:
            r = QRectF(1.5, -rund - 4, lang, tiefe + rund + 4)
        grund = QColor(THEME["flaeche"])
        grund.setAlpha(238)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grund)
        p.drawRoundedRect(r, rund, rund)
        farben, fluss = self._ring_farben(), self._winkel / 360.0
        a, b = (QPointF(-fluss * voll, 0), QPointF((1 - fluss) * voll, 0)) if self.rand == "oben" else \
            (QPointF(0, -fluss * voll), QPointF(0, (1 - fluss) * voll))
        v = QLinearGradient(a, b)
        v.setSpread(QLinearGradient.Spread.RepeatSpread)
        for pos, c in ((0.0, farben[0]), (0.33, farben[1]), (0.66, farben[2]), (1.0, farben[0])):
            v.setColorAt(pos, QColor(c))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for breite, deckung in ((7.0, 0.10 + 0.10 * self.arbeit), (4.0, 0.22 + 0.15 * self.arbeit), (1.7, 1.0)):
            p.setOpacity(deckung)
            p.setPen(QPen(QBrush(v), breite))
            p.drawRoundedRect(r, rund, rund)
        p.setOpacity(0.35 * self.dehnung)            # Trennstrich zwischen Auge und den übrigen Knöpfen
        s = RAND_KOPFZONE + 3 * RAND_SCHRITT - 2.5
        q = {"rechts": RAND_DICKE - 34, "links": 12, "oben": 12}[self.rand]
        p.setPen(QPen(QColor(farben[1]), 1))
        p.drawLine(*((QPointF(s, q), QPointF(s, q + 22)) if self.rand == "oben" else (QPointF(q, s), QPointF(q + 22, s))))
        p.setOpacity(1.0)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.knopf.emit("auge_zu")
            return
        super().keyPressEvent(e)

    def groesse_setzen(self, g: int) -> None:
        g = max(steuerung.GROESSE_MIN, min(steuerung.GROESSE_MAX, int(g)))
        if self.rand:                               # die Leiste hat ihr eigenes Maß
            self._groesse_frei = g
            return
        if g != self.groesse:
            self.groesse = g
            self.setFixedSize(g + 2 * RAND, g + 2 * RAND)
            self.update()

    def bild_setzen(self, pfad: Path | None) -> None:
        pix = QPixmap(str(pfad)) if pfad else QPixmap()
        neu = None if pix.isNull() else pix
        if self.bild is not None and neu is not None and self._film is None:
            self._alt_bild, self._wechsel = self.bild, time.time()
        self.bild = neu
        self.update()

    def film_starten(self, pfad: Path, fertig, runden: int = 2, ton: str | None = None,
                     schleife: bool = False) -> None:
        """Bewegtes Porträt in der Kugel – rund, oder freigestellt (…_frei_kugel.webp) als ganze Figur ohne
        Kreis; mit `ton` (WAV) spricht sie dazu. `schleife`: läuft bis `film_ausklingen`. Danach ruft es
        `fertig` (das Bild kommt zurück)."""
        self.film_stoppen(melden=False)
        film = QMovie(str(pfad), parent=self)        # Qt besitzt den Film: Freigabe nur über deleteLater
        if not film.isValid():
            film.deleteLater()
            if fertig:                               # sonst bliebe das letzte Bild eines vorigen Films stehen
                fertig()
            return
        if self.bild is not None:                    # vom Standbild weich in den Film
            self._alt_bild, self._wechsel = self.bild, time.time()
        self._film, self._film_fertig = film, fertig
        self._film_rund = not Path(pfad).name.endswith("_frei_kugel.webp")
        self._schleife = schleife
        self._film_rest = 10 ** 9 if schleife else runden * max(1, film.frameCount())
        film.frameChanged.connect(self._film_bild)
        film.start()
        self._film_ton = bool(ton)
        if ton:
            try:
                import winsound
                winsound.PlaySound(str(ton), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            except Exception:
                self._film_ton = False

    def _film_bild(self, _nr: int) -> None:
        if self._film is None:
            return
        self.bild, self._rund = self._film.currentPixmap(), self._film_rund
        self.update()
        self._film_rest -= 1
        if self._film_rest <= 0:
            self.film_stoppen()

    def film_stoppen(self, melden: bool = True) -> None:
        if self._film is None:
            return
        self._film.stop()
        self._film.deleteLater()                     # kann aus frameChanged des Films selbst kommen
        if getattr(self, "_film_ton", False):
            self._film_ton = False
            try:
                import winsound
                winsound.PlaySound(None, 0)
            except Exception:
                pass
        fertig, self._film, self._film_fertig, self._rund = self._film_fertig, None, None, False
        self._schleife = False
        if melden and fertig:
            fertig()

    @property
    def schleife_laeuft(self) -> bool:
        return self._film is not None and self._schleife

    def film_ausklingen(self) -> None:
        """Schleife beenden: die laufende Runde und noch eine zeigen, dann blendet das Bild weich zurück."""
        if not self.schleife_laeuft:
            return
        n = max(1, self._film.frameCount())
        self._schleife = False
        self._film_rest = max(1, n - 1 - self._film.currentFrameNumber()) + n

    def bewegen(self, art: str) -> None:
        """Kurze Geste: huepfen (hoch und runter), wackeln (kippen), nicken (ducken), gaehnen (strecken)."""
        self._bewegung, self._bewegung_start = art, time.time()

    def funken(self) -> None:
        jetzt = time.time()
        self._funken = [(jetzt + i * 0.12, i * math.tau / 5) for i in range(5)]

    def welle(self) -> None:
        jetzt = time.time()
        self._wellen = [w for w in self._wellen if jetzt - w < WELLE_S][-2:] + [jetzt]

    def herzen(self) -> None:
        jetzt = time.time()
        self._herzen = [h for h in self._herzen if jetzt - h[0] < 1.6][-6:]
        for i in range(3):
            self._herzen.append((jetzt + i * 0.18, random.uniform(-0.35, 0.35)))

    def _geste(self) -> tuple[float, float, float]:
        """(Hebung in px, Drehung in Grad, Stauchung) der laufenden Geste. Stauchung < 0 = strecken."""
        if not self._bewegung:
            return 0.0, 0.0, 0.0
        t = time.time() - self._bewegung_start
        if t > (1.8 if self._bewegung == "gaehnen" else 1.2):
            self._bewegung = ""
            return 0.0, 0.0, 0.0
        if self._bewegung == "gaehnen":
            return 0.0, 0.0, -abs(math.sin(t * math.pi / 1.8)) * 0.14
        if self._bewegung == "huepfen":
            return abs(math.sin(t * math.pi / 0.6)) * RAND * 0.9 * (1 - t / 1.4), 0.0, 0.0
        if self._bewegung == "wackeln":
            return 0.0, math.sin(t * math.pi * 5) * 12 * (1 - t / 1.2), 0.0
        if self._bewegung == "nicken":
            return 0.0, 0.0, abs(math.sin(t * math.pi / 0.6)) * 0.18
        return 0.0, 0.0, 0.0

    # --- Zeichnen
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        kern, glanz = self._farben()
        m = self.width() / 2
        if self.rand:
            self._leiste_malen(p)
            m = self.groesse / 2 + 15
            p.translate(self.kopf() - QPointF(m, m))
        self._grund = p.worldTransform()
        atem = 0.5 + 0.5 * math.sin(self.phase)
        hoch, dreh, stauch = self._geste()
        if self.schlaeft:
            p.setOpacity(0.72)
        if self.bild is not None and self._film is not None and not self._rund:   # freigestellte Figur
            self._bild_malen(p, kern, m, atem, hoch, dreh, stauch)
            self._extras(p, m)
            p.end()
            return
        self._rund_malen(p, m, atem, hoch, dreh, stauch)
        self._extras(p, m)
        p.end()

    def _ring_farben(self) -> tuple[str, str, str]:
        if self.beschaeftigt and self.farbe not in ("gelb", "rot"):
            return RING_FARBEN["gruen"]
        return RING_FARBEN.get(self.farbe, RING_FARBEN["gruen"])

    def _rund_malen(self, p: QPainter, m: float, atem: float, hoch: float, dreh: float, stauch: float) -> None:
        """Gesicht rund im Leuchtring (wie die OfficeAI): Ring in Lagenfarbe, pulsiert bei Alarm, dreht sich beim
        Arbeiten; ohne Bild ein Farbverlauf mit dem Anfangsbuchstaben."""
        g = self.groesse
        farben = self._ring_farben()
        warn = self.farbe in ("gelb", "rot")
        mitte = QPointF(m + self._blick[1], m - hoch)
        glut = 0.7 + 0.3 * atem if self.farbe == "rot" else 0.55 + 0.2 * atem if warn else 0.38 + 0.22 * atem
        glut = min(1.0, glut + 0.3 * self.arbeit + 0.15 * self._hebung) * (0.5 if self.schlaeft else 1.0)
        KG.glut_malen(p, QPointF(m, m), g / 2, m, farben[1], glut)
        dicke = max(3.0, g * 0.06) + (2.0 * atem if warn else 0.0)
        bahn = (g / 2 + dicke + 2, m - 5)
        funken = 0.0 if self.schlaeft else 0.6 + 0.4 * self.arbeit
        KG.funken_malen(p, mitte, *bahn, self.funken_zeit, funken, vorn=False)    # hinter der Kugel
        p.setPen(Qt.PenStyle.NoPen)
        p.save()
        skala = 0.96 + 0.03 * atem + 0.05 * self._hebung
        p.translate(m + self._blick[1], m - hoch)
        p.rotate(dreh + self._blick[0])
        p.scale(skala * (1 + stauch * 0.4), skala * (1 - stauch))
        r = g / 2
        ring = QConicalGradient(QPointF(0, 0), -self._winkel % 360)
        for pos, c in ((0.0, farben[0]), (0.33, farben[1]), (0.66, farben[2]), (1.0, farben[0])):
            ring.setColorAt(pos, QColor(c))
        p.setBrush(QBrush(ring))
        p.drawEllipse(QPointF(0, 0), r + dicke, r + dicke)
        self._lichtpunkte(p, r + dicke / 2, max(3.5, dicke * 1.2), QColor(farben[1]))
        kreis = QPainterPath()
        kreis.addEllipse(QPointF(0, 0), r, r)
        p.setClipPath(kreis)
        KG.kugel_malen(p, QPointF(0, 0), r)
        if self.bild is not None and not self.bild.isNull():
            deckung = p.opacity()
            t = (time.time() - self._wechsel) / WECHSEL_S
            if self._alt_bild is not None and t < 1.0:              # weicher Übergang zum neuen Bild
                p.setOpacity(deckung * (1.0 - t))
                self._rund_pix(p, self._alt_bild, r)
                p.setOpacity(deckung * t)
            else:
                self._alt_bild = None
            self._rund_pix(p, self.bild, r, *self._schweben(r))
            p.setOpacity(deckung)
            self._schimmer(p, r)
        else:
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Segoe UI", max(9, int(g * 0.3)), QFont.Weight.Bold))
            p.drawText(QRectF(-r, -r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, self.buchstabe)
        if self.schwebt or self.ablage:
            p.fillPath(kreis, QColor(255, 255, 255, 60 if self.ablage else 30))
        p.restore()
        KG.funken_malen(p, mitte, *bahn, self.funken_zeit, funken, vorn=True)

    def _schweben(self, r: float) -> tuple[float, float, float]:
        """(Zoom, dx, dy) des Standbilds beim Arbeiten: langsam rein und raus, leicht wandernd. Der Zoom ist
        stets größer als der Versatz, damit kein Bildrand in den Kreis rutscht."""
        a = self.arbeit
        if self._film is not None or a <= 0.0:
            return 1.0, 0.0, 0.0
        w = math.tau * time.monotonic() / SCHWEBEN_S
        return 1.0 + a * (0.11 + 0.04 * math.sin(w)), a * r * 0.05 * math.sin(w * 0.7), a * r * 0.04 * math.cos(w * 0.9)

    def _schimmer(self, p: QPainter, r: float) -> None:
        """Lichtband, das beim Arbeiten schräg übers Standbild zieht (im Kreis-Clip)."""
        if self._film is not None or self.arbeit <= 0.0:
            return
        t = (time.monotonic() % SCHIMMER_S) / SCHIMMER_LAUF_S
        if t >= 1.0:
            return
        c = -1.4 * r + t * 2.8 * r                    # Mitte des Bands auf der Diagonale
        lauf = QLinearGradient(QPointF(c - 0.35 * r, c - 0.35 * r), QPointF(c + 0.35 * r, c + 0.35 * r))
        lauf.setColorAt(0.0, QColor(255, 255, 255, 0))
        lauf.setColorAt(0.5, QColor(255, 255, 255, int(85 * self.arbeit)))
        lauf.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(-r, -r, 2 * r, 2 * r), QBrush(lauf))

    def _lichtpunkte(self, p: QPainter, bahn: float, gross: float, farbe: QColor) -> None:
        """Drei kleine Lichter kreisen beim Arbeiten auf dem Ring und funkeln leicht."""
        if self.arbeit <= 0.0:
            return
        t = time.monotonic()
        for k in range(3):
            w = t * 2.4 + k * math.tau / 3
            mitte = QPointF(math.cos(w) * bahn, math.sin(w) * bahn)
            a = self.arbeit * (0.65 + 0.35 * math.sin(t * 5.0 + k * 2.0))
            licht = QRadialGradient(mitte, gross)
            licht.setColorAt(0.0, QColor(255, 255, 255, int(235 * a)))
            c = QColor(farbe)
            c.setAlpha(int(150 * a))
            licht.setColorAt(0.45, c)
            c.setAlpha(0)
            licht.setColorAt(1.0, c)
            p.setBrush(QBrush(licht))
            p.drawEllipse(mitte, gross, gross)

    def _rund_pix(self, p: QPainter, bild: QPixmap, r: float, zoom: float = 1.0, dx: float = 0.0,
                  dy: float = 0.0) -> None:
        """Bild quadratisch zuschneiden – oben angesetzt, dort ist meist das Gesicht – und in den Kreis malen."""
        seite = max(1, int(round(2 * r * 2)))
        if self._skaliert is None or self._skaliert[0] != bild.cacheKey() or self._skaliert[1] != seite:
            pix = bild.scaled(QSize(seite, seite), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                              Qt.TransformationMode.SmoothTransformation)
            if bild is self.bild:
                self._skaliert = (bild.cacheKey(), seite, pix)
        else:
            pix = self._skaliert[2]
        kante = min(pix.width(), pix.height())
        quelle = QRectF((pix.width() - kante) / 2, 0, kante, kante)
        p.drawPixmap(QRectF(-r * zoom + dx, -r * zoom + dy, 2 * r * zoom, 2 * r * zoom), pix, quelle)

    def _extras(self, p: QPainter, m: float) -> None:
        """Über der Kugel: Lichtwellen, „z Z“ im Schlaf, aufsteigende Herzen nach dem Streicheln."""
        p.setWorldTransform(self._grund)
        p.setOpacity(1.0)
        jetzt = time.time()
        if self._wellen:
            farbe = QColor(self._ring_farben()[1])
            innen, aussen = self.groesse / 2 + max(3.0, self.groesse * 0.06), m - 1.5
            p.setBrush(Qt.BrushStyle.NoBrush)
            for start in self._wellen:
                t = (jetzt - start) / WELLE_S
                if not 0 <= t < 1:
                    continue
                weich = 1 - (1 - t) ** 3                          # schnell raus, sanft auslaufen
                farbe.setAlpha(int(200 * (1 - t)))
                p.setPen(QPen(farbe, 0.8 + 2.4 * (1 - t)))
                r = innen + (aussen - innen) * weich
                p.drawEllipse(QPointF(m, m), r, r)
            self._wellen = [w for w in self._wellen if jetzt - w < WELLE_S]
        if self.beschaeftigt and (text := _bilder_ziffer()):
            self._ziffer_malen(p, m, text)
        if self.schlaeft:
            f = QFont("Segoe UI", max(7, int(self.groesse * 0.14)), QFont.Weight.Bold)
            for i, zeichen in enumerate("zZ"):
                t = (self.phase * 0.25 + i * 0.5) % 1.0
                p.setFont(f)
                p.setPen(QColor(220, 230, 255, int(220 * (1 - t))))
                p.drawText(QRectF(m + self.groesse * 0.22 + i * 7, RAND * 0.2 + (1 - t) * RAND * 1.2 + i * 2, 20, 20),
                           Qt.AlignmentFlag.AlignLeft, zeichen)
        jetzt = time.time()
        for start, versatz in self._herzen:
            t = jetzt - start
            if not 0 <= t < 1.6:
                continue
            p.setFont(QFont("Segoe UI Emoji", max(8, int(self.groesse * 0.16))))
            p.setPen(QColor(255, 105, 150, int(255 * (1 - t / 1.6))))
            x = m + versatz * self.groesse * 0.6 - 7
            y = m - self.groesse * 0.3 - t * RAND * 1.6
            p.drawText(QRectF(x, y, 20, 20), Qt.AlignmentFlag.AlignCenter, "♥")
        for start, winkel in self._funken:
            t = jetzt - start
            if not 0 <= t < 1.6:
                continue
            w = winkel + t * 4.0
            p.setFont(QFont("Segoe UI Symbol", max(7, int(self.groesse * 0.13))))
            p.setPen(QColor(255, 215, 90, int(255 * (1 - t / 1.6))))
            x = m + math.cos(w) * self.groesse * 0.42 - 7
            y = m - self.groesse * 0.42 + math.sin(w) * self.groesse * 0.12 - 7
            p.drawText(QRectF(x, y, 16, 16), Qt.AlignmentFlag.AlignCenter, "✦")

    def _ziffer_malen(self, p: QPainter, m: float, text: str) -> None:
        """Kleines Schild unten rechts an der Kugel: welches Bild sie gerade malt („2/5“)."""
        g = self.groesse
        f = QFont("Segoe UI", -1, QFont.Weight.Bold)
        f.setPixelSize(max(10, int(g * 0.17)))
        h = f.pixelSize() * 1.5
        b = max(h, QFontMetricsF(f).horizontalAdvance(text) + h * 0.7)
        mitte = QPointF(min(m + g * 0.36, 2 * m - b / 2 - 1), min(m + g * 0.36, 2 * m - h / 2 - 1))
        feld = QRectF(mitte.x() - b / 2, mitte.y() - h / 2, b, h)
        p.setPen(QPen(QColor(self._ring_farben()[1]), 1.5))
        p.setBrush(QColor(20, 16, 31, 235))
        p.drawRoundedRect(feld, h / 2, h / 2)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(feld, Qt.AlignmentFlag.AlignCenter, text)

    def _farben(self):
        """(Kern, Glanz) für den Lichthof der freigestellten Figur: Lagenfarbe – oder Regenbogen beim Arbeiten."""
        if not self.beschaeftigt:
            return FARBEN.get(self.farbe, FARBEN["gruen"])
        ton = (self.phase * 0.06) % 1.0
        kern = QColor.fromHsvF(ton, 0.75, 0.95)
        glanz = QColor.fromHsvF(ton, 0.35, 1.0)
        return ((kern.red(), kern.green(), kern.blue()), (glanz.red(), glanz.green(), glanz.blue()))

    def _bild_malen(self, p: QPainter, kern, m: float, atem: float, hoch: float, dreh: float, stauch: float) -> None:
        """Das Bild der Persönlichkeit: Lichthof in Lagenfarbe dahinter, leichtes Atmen,
        Anheben unter der Maus, Gesten; die drei Denk-Punkte unten wie bei der Kugel."""
        g = self.groesse
        skala = 0.96 + 0.03 * atem + 0.05 * self._hebung
        hof = QRadialGradient(m, m, g / 2 + RAND)
        a = 110 if self.farbe == "rot" else 70
        hof.setColorAt(0.0, _qc(kern, a))
        hof.setColorAt(0.6, _qc(kern, int(a * 0.6)))
        hof.setColorAt(1.0, _qc(kern, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(hof))
        p.drawEllipse(QRectF(RAND * 0.2, RAND * 0.2, 2 * m - RAND * 0.4, 2 * m - RAND * 0.4))
        p.save()
        p.translate(m + self._blick[1], m - hoch)
        p.rotate(dreh + self._blick[0])
        p.scale(skala * (1 + stauch * 0.4), skala * (1 - stauch))
        if self._rund:                              # bewegtes Porträt: Gesicht im Kreis
            weg = QPainterPath()
            weg.addEllipse(QRectF(-g / 2, -g / 2, g, g))
            p.setClipPath(weg)
        deckung = p.opacity()
        t = (time.time() - self._wechsel) / WECHSEL_S
        if self._alt_bild is not None and t < 1.0:  # weicher Übergang zum neuen Bild
            p.setOpacity(deckung * (1.0 - t))
            self._pix_malen(p, self._alt_bild, g)
            p.setOpacity(deckung * t)
        else:
            self._alt_bild = None
        self._pix_malen(p, self.bild, g)
        p.setOpacity(deckung)
        p.restore()
        if self.beschaeftigt:
            for k in range(3):
                an = int((self.phase * 2.5) % 3) == k
                p.setBrush(QColor(255, 255, 255, 235 if an else 110))
                p.setPen(QPen(_qc(kern, 200), 1))
                p.drawEllipse(QRectF(m + (k - 1) * 9 - 3, 2 * m - RAND - 2, 6, 6))

    def _pix_malen(self, p: QPainter, bild: QPixmap, g: int) -> None:
        modus = (Qt.AspectRatioMode.KeepAspectRatioByExpanding if self._rund
                 else Qt.AspectRatioMode.KeepAspectRatio)
        pix = bild.scaled(QSize(g, g), modus, Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap(QRectF(-pix.width() / 2, -pix.height() / 2, pix.width(), pix.height()).toRect(), pix)

    def takt(self) -> None:
        jetzt = time.monotonic()
        dt = min(0.1, max(0.0, jetzt - self._zuletzt))   # nach Pausen (versteckt) kein Sprung
        self._zuletzt = jetzt
        schritt = 0.055 if self.farbe != "rot" else 0.16  # je Bild bei PULS_MS; im langsamen Takt gleich schnell
        self.phase += schritt * (dt * 1000.0 / PULS_MS) * (0.35 if self.schlaeft else self.atem)
        self._dreh += ((DREH_ARBEIT if self.beschaeftigt else DREH_RUHE) - self._dreh) * min(1.0, dt * 2.5)
        self._winkel = (self._winkel + self._dreh * dt) % 360
        self.funken_zeit += dt * (1.0 + (KG.ARBEIT_TEMPO - 1.0) * self.arbeit)
        ziel = 1.0 if self.beschaeftigt and not self.schlaeft else 0.0
        self.arbeit += (ziel - self.arbeit) * min(1.0, dt * 3.0)
        if ziel == 0.0 and self.arbeit < 0.01:
            self.arbeit = 0.0
        ziel = (0.0, 0.0)
        if self.blick_an and not self.schlaeft and self._druck is None and self.isVisible():
            mitte, maus = self.kopf_feld().center(), QCursor.pos()
            ziel = L.blick((mitte.x(), mitte.y()), (maus.x(), maus.y()))
        for i in (0, 1):
            self._blick[i] += (ziel[i] - self._blick[i]) * 0.08
        if self.rand:
            self._breit += ((1.0 if self.schwebt else 0.0) - self._breit) * min(1.0, dt * 9)
            for k in self.knoepfe.values():
                k.farbe = QColor(self._ring_farben()[1])
                k.ticken(dt)
        ziel = 1.0 if (self.schwebt or self.ablage or self._nah) else 0.0
        self._hebung += (ziel - self._hebung) * 0.18
        self.update()

    # --- Maus
    def enterEvent(self, _e) -> None:
        self.schwebt = True
        self._verweil.start()

    def _verweilen(self) -> None:
        if (self.schwebt and self._druck is None and not self.ablage and self.isVisible()
                and self._im_kopf(QPointF(self.mapFromGlobal(QCursor.pos())))):
            self.verweilt.emit()

    def leaveEvent(self, _e) -> None:
        self._verweil.stop()
        self.verlassen.emit()
        self.schwebt = False
        self._maus = None
        self._streichel = [0.0, 0.0]
        self._beruehrung.zuruecksetzen()

    # --- Ablegen (Drag & Drop)
    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()):
            self.ablage = True
            e.acceptProposedAction()

    def dragLeaveEvent(self, _e) -> None:
        self.ablage = False

    def dropEvent(self, e) -> None:
        self.ablage = False
        pfade = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if pfade:
            e.acceptProposedAction()
            self.abgelegt.emit(pfade[:5])

    def _streicheln(self, punkt: QPoint) -> None:
        """Maus kreist über der Kugel (ohne Klick): genug Weg in kurzer Zeit = gestreichelt."""
        jetzt = time.time()
        if self._maus is not None:
            if jetzt - self._streichel[1] > 2.5:
                self._streichel = [0.0, jetzt]
            self._streichel[0] += (punkt - self._maus).manhattanLength()
            if self._streichel[0] > 600 and jetzt - self._gestreichelt > 8:
                self._gestreichelt = jetzt
                self._streichel = [0.0, jetzt]
                self.herzen()
                self.gestreichelt.emit()
        self._maus = punkt

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            self.gestupst.emit()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self._verweil.stop()
            self._druck_punkt = e.globalPosition().toPoint()
            self._druck = self._druck_punkt - self.frameGeometry().topLeft()
            self._bewegt = False

    def mouseMoveEvent(self, e) -> None:
        if self._druck is None:
            punkt = e.globalPosition().toPoint()
            if not self._im_kopf(e.position()):     # auf der Leiste neben dem Gesicht
                self._verweil.stop()
                return
            self._verweil.start()                   # erst wenn die Maus ruht (Kreisen = Streicheln)
            self._streicheln(punkt)
            if (art := self._beruehrung.fuettern(punkt.x(), punkt.y(), time.time())):
                self.beruehrt.emit(art)
            return
        punkt = e.globalPosition().toPoint()
        if not self._bewegt:
            # Zittern beim Klicken ist kein Ziehen: erst ab der System-Zieh-Distanz zum Druckpunkt.
            if (punkt - self._druck_punkt).manhattanLength() < QApplication.startDragDistance():
                return
            self._bewegt = True
        if self.rand:
            g = _schirm(self.geometry().center())
            weg = {"links": punkt.x() - g.left(), "rechts": g.right() - punkt.x(), "oben": punkt.y() - g.top()}
            if weg[self.rand] < RAND_LOS:           # an der Kante entlang
                ecke = punkt - self._druck
                self._an_kante(g, ecke.x() if self.rand == "oben" else ecke.y())
                self.gezogen.emit()
                return
            self.abloesen(punkt)
            self._druck = QPoint(self.width() // 2, self.height() // 2)
        self.move(punkt - self._druck)
        self._nah = bool(self.rand_treffer(punkt))
        self.gezogen.emit()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton:
            return
        bewegt, gedrueckt, self._druck = self._bewegt, self._druck is not None, None
        self._nah = False
        if bewegt:
            if not self.rand and (rand := self.rand_treffer(e.globalPosition().toPoint())):
                self.andocken(rand)
            self.gezogen.emit()
        elif gedrueckt and self._im_kopf(e.position()):
            self.geklickt.emit()

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._im_kopf(e.position()):
            self._druck = None                      # das Loslassen danach ist kein weiterer Klick
            self.doppelt.emit()


# ================================================================ Die Blase

class _Blase(QWidget):
    geklickt = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 12)
        lay.setSpacing(4)
        self.titel = QLabel("")
        self.titel.setStyleSheet(f"background: transparent; border: none; color: {THEME['text']}; font-weight: 600;")
        self.titel.hide()
        lay.addWidget(self.titel)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(340)
        self.label.setTextFormat(Qt.TextFormat.MarkdownText)
        self.label.setStyleSheet(f"background: transparent; border: none; color: {THEME['text']};")
        lay.addWidget(self.label)
        self.vorschau = QLabel("")
        self.vorschau.setStyleSheet("background: transparent; border: none;")
        self.vorschau.hide()
        lay.addWidget(self.vorschau)
        self.ernst = False
        self._anim = QPropertyAnimation(self, b"windowOpacity")
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def zeigen(self, text: str, ernst: bool, bild: Path | None = None, titel: str = "") -> None:
        self.ernst = ernst
        self.titel.setText(titel)
        self.titel.setVisible(bool(titel))
        self.label.setMinimumWidth(300 if len(text) > 60 else 0)   # längere Antworten nicht als schmale Säule
        self.label.setText(text)
        self.label.setVisible(bool(text))
        pix = QPixmap(str(bild)) if bild else QPixmap()
        if not pix.isNull():
            self.vorschau.setPixmap(pix.scaled(QSize(180, 180), Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
            self.vorschau.show()
        self.adjustSize()
        self.setWindowOpacity(0.0)
        self.show()
        self._anim.stop(); self._anim.setStartValue(0.0); self._anim.setEndValue(1.0); self._anim.start()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(THEME["flaeche"]))
        p.setPen(QPen(QColor(THEME["rot"] if self.ernst else THEME["rand"]), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 16, 16)
        p.end()

    def mousePressEvent(self, _e) -> None:
        self.geklickt.emit()


# ================================================================ Das Eingabefeld an der Kugel

class _Feld(QWidget):
    """Leiste an der Kugel: klappt aus ihr heraus (aufklappen/zuklappen), oben Name und Lage, darunter tippen –
    Enter sendet; 💬 öffnet das Chatfenster mit dem Verlauf; Esc schließt. Der Rand glüht in den Ringfarben und
    wandert langsam; denkt sie nach, laufen Punkte hinter der Lage."""
    senden = Signal(str)
    verlauf = Signal()
    zu = Signal()

    def __init__(self, name: str) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)   # beim Drüberfahren kein Fokus-Klau
        self.setFixedSize(FELD_BREITE, FELD_HOEHE)
        self.anker = "rechts"                       # Seite, an der die Kugel sitzt: von dort klappt die Leiste aus
        self.auf = 0.0                              # 0 = eingeklappt (ein Kreis an der Kugel) … 1 = ganz offen
        self.offen = False
        self.farben = RING_FARBEN["gruen"]
        self.denkt = False
        self._lage = ""
        self._fluss = 0.0                           # wandernder Verlauf am Rand
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._auf_setzen)
        self._anim.finished.connect(self._anim_fertig)
        self._takt = QTimer(self)
        self._takt.setInterval(50)
        self._takt.timeout.connect(self._ticken)
        self._inhalt = QWidget(self)                # ohne Layout: gleitet mit der Leiste (_auf_setzen)
        self._inhalt.setObjectName("kugelleiste")
        self._inhalt.setStyleSheet(
            f"QWidget#kugelleiste {{ background: transparent; }} QLabel {{ background: transparent; }} "
            f"QLineEdit {{ background: transparent; border: none; padding: 0 2px; color: {THEME['text']}; "
            f"selection-background-color: {THEME['pink']}; }} QPushButton {{ background: {THEME['flaeche2']}; "
            f"color: {THEME['text']}; border: none; border-radius: 15px; padding: 0; }} "
            f"QPushButton:hover {{ background: {THEME['flaeche3']}; }} QPushButton#los {{ background: {THEME['pink']}; "
            f"color: #ffffff; }}")
        self._deckung = QGraphicsOpacityEffect(self._inhalt)
        self._deckung.setOpacity(0.0)
        self._inhalt.setGraphicsEffect(self._deckung)
        v = QVBoxLayout(self._inhalt)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        kopf = QHBoxLayout()
        kopf.setSpacing(6)
        self.k_name = QLabel()
        self.k_name.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        self.k_name.setStyleSheet(f"color: {THEME['text']};")
        kopf.addWidget(self.k_name)
        self.k_lage = QLabel()
        self.k_lage.setFont(QFont("Segoe UI", 8))
        kopf.addWidget(self.k_lage)
        for w in (self.k_name, self.k_lage):
            w.setFixedHeight(16)                        # Kopfzeile 16 + Eingabezeile 30 = Höhe des Inhalts
        kopf.addStretch(1)
        v.addLayout(kopf)
        h = QHBoxLayout()
        h.setSpacing(6)
        v.addLayout(h)
        self.eingabe = QLineEdit()
        self.eingabe.setFont(QFont("Segoe UI", 10))
        self.eingabe.setFixedHeight(28)
        self.eingabe.returnPressed.connect(self._senden)
        h.addWidget(self.eingabe, 1)
        self.k_verlauf = QPushButton("💬")
        self.k_verlauf.setToolTip("Verlauf: das große Chatfenster")
        self.k_verlauf.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.k_verlauf.clicked.connect(self.verlauf.emit)
        self.k_verlauf.setFixedSize(30, 30)
        h.addWidget(self.k_verlauf)
        self.k_los = QPushButton("➤")
        self.k_los.setObjectName("los")
        self.k_los.setToolTip("Senden (Enter)")
        self.k_los.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.k_los.clicked.connect(self._senden)
        self.k_los.setFixedSize(30, 30)
        h.addWidget(self.k_los)
        self.name_setzen(name)
        self.lage_setzen("ist für dich da", RING_FARBEN["gruen"], False)
        self._auf_setzen(0.0)

    def name_setzen(self, name: str) -> None:
        self.k_name.setText(name)
        self.eingabe.setPlaceholderText(f"Schreib {name} etwas …")

    def lage_setzen(self, text: str, farben: tuple[str, str, str], denkt: bool) -> None:
        """Zeile über der Eingabe: farbiger Punkt und Wort zur Lage; denkt sie nach, laufen Punkte dahinter."""
        self.farben, self.denkt, self._lage = farben, denkt, text
        self._lage_zeigen()
        self.update()

    def _lage_zeigen(self) -> None:
        punkte = "." * (1 + int(self._fluss * 6) % 3) if self.denkt else ""
        self.k_lage.setText(f"<span style='color:{self.farben[0]}'>●</span> "
                            f"<span style='color:{THEME['leise']}'>{self._lage}{punkte}</span>")

    def aufklappen(self) -> None:
        self.offen = True
        self.show()
        self._takt.start()
        self._fahren(1.0, LEISTE_AUF_MS, QEasingCurve.Type.OutCubic)

    def zuklappen(self) -> None:
        if not self.offen:
            return
        self.offen = False
        if not self.isVisible():
            return
        self._fahren(0.0, LEISTE_ZU_MS, QEasingCurve.Type.InCubic)

    def _fahren(self, ziel: float, ms: int, kurve) -> None:
        self._anim.stop()
        self._anim.setStartValue(float(self.auf))
        self._anim.setEndValue(ziel)
        self._anim.setDuration(max(1, int(ms * abs(ziel - self.auf))))
        self._anim.setEasingCurve(kurve)
        self._anim.start()

    def _auf_setzen(self, wert) -> None:
        """Der Inhalt gleitet mit der freien Kante der Leiste aus der Kugel und blendet dabei ein; was noch
        hinter der Kugel steckt, schneidet der Fensterrand ab."""
        self.auf = max(0.0, min(1.0, float(wert)))
        self._deckung.setOpacity(max(0.0, min(1.0, (self.auf - 0.35) / 0.65)))
        voll = self.width() - 34                     # rechts Luft bis zur Rundung der Leiste
        versatz = int(round(self.pille().left() - 1.5)) if self.anker == "rechts" else \
            -int(round(self.width() - 3.0 - self.pille().width()))
        self._inhalt.setGeometry(20 + versatz, 6, voll, self.height() - 12)
        self.update()

    def _anim_fertig(self) -> None:
        if not self.offen:
            self._takt.stop()
            self.hide()

    def hideEvent(self, e) -> None:
        self._anim.stop()
        self._takt.stop()
        self.auf = 0.0
        self._deckung.setOpacity(0.0)
        super().hideEvent(e)

    def _ticken(self) -> None:
        self._fluss = (self._fluss + 0.006) % 1.0
        if self.denkt:
            self._lage_zeigen()
        self.update()

    def pille(self) -> QRectF:
        """Fläche der Leiste beim jetzigen Aufklappen – an der Seite der Kugel verankert."""
        h, w = self.height() - 3.0, self.width() - 3.0
        breite = h + (w - h) * self.auf
        x = 1.5 + (w - breite if self.anker == "rechts" else 0.0)
        return QRectF(x, 1.5, breite, h)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.pille()
        rund = r.height() / 2
        p.setOpacity(min(1.0, 0.35 + self.auf))
        p.setPen(Qt.PenStyle.NoPen)
        grund = QColor(THEME["flaeche"])
        grund.setAlpha(246)
        p.setBrush(grund)
        p.drawRoundedRect(r, rund, rund)
        _glut_rand(p, r, rund, self.farben, self._fluss)
        p.end()

    def _senden(self) -> None:
        text = self.eingabe.text().strip()
        if text:
            self.eingabe.clear()
            self.senden.emit(text)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.zu.emit()
            return
        super().keyPressEvent(e)


# ================================================================ Das Chatfenster

def _glut_rand(p: QPainter, r: QRectF, rund: float, farben: tuple[str, str, str], fluss: float,
               stift: float = 1.6) -> None:
    """Rand im Verlauf der Ringfarben, der mit `fluss` (0…1) langsam wandert – Leiste, Chatfenster, Eingabe."""
    verlauf = QLinearGradient(r.left() - fluss * r.width(), 0, r.right() - fluss * r.width(), 0)
    verlauf.setSpread(QLinearGradient.Spread.RepeatSpread)
    for pos, c in ((0.0, farben[0]), (0.33, farben[1]), (0.66, farben[2]), (1.0, farben[0])):
        verlauf.setColorAt(pos, QColor(c))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QBrush(verlauf), stift))
    p.drawRoundedRect(r, rund, rund)


class _Portraet(QWidget):
    """Profilbild rund im Ring der Lagefarben; ohne Bild der Anfangsbuchstabe auf dem Farbverlauf."""

    def __init__(self, d: int) -> None:
        super().__init__()
        self.setFixedSize(d, d)
        self.pix: QPixmap | None = None
        self.name = ""
        self.farben = RING_FARBEN["gruen"]

    def setzen(self, pix: QPixmap | None, name: str, farben: tuple[str, str, str] | None = None) -> None:
        d = self.width() * 2                                     # doppelt, damit es auf hoher Auflösung scharf bleibt
        self.pix = None if pix is None or pix.isNull() else pix.scaled(
            d, d, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        self.name = name
        if farben:
            self.farben = farben
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2)
        pfad = QPainterPath()
        pfad.addEllipse(r)
        if self.pix is not None:
            p.save()
            p.setClipPath(pfad)
            q = self.pix
            ziel = QRectF(r)
            quelle = QRectF((q.width() - min(q.width(), q.height())) / 2, (q.height() - min(q.width(), q.height())) / 2,
                            min(q.width(), q.height()), min(q.width(), q.height()))
            p.drawPixmap(ziel, q, quelle)
            p.restore()
        else:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0.0, QColor(self.farben[0]))
            g.setColorAt(1.0, QColor(self.farben[2]))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawEllipse(r)
            p.setPen(QColor("#ffffff"))
            f = QFont("Segoe UI")
            f.setPixelSize(max(8, int(self.height() * 0.45)))
            f.setWeight(QFont.Weight.Bold)
            p.setFont(f)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, (self.name or "?")[:1].upper())
        rand = QConicalGradient(r.center(), 90)
        for pos, c in ((0.0, self.farben[0]), (0.5, self.farben[1]), (1.0, self.farben[0])):
            rand.setColorAt(pos, QColor(c))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(rand), 1.8))
        p.drawEllipse(r)
        p.end()


class _Pille(QWidget):
    """Eingabe des Chatfensters als runde Pille: Rand leise, mit Fokus im Verlauf der Ringfarben."""

    def __init__(self, panel: "_Panel") -> None:
        super().__init__()
        self.panel = panel
        self.setObjectName("pille")

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(THEME["flaeche2"]))
        p.drawRoundedRect(r, 20, 20)
        if self.panel.eingabe.hasFocus():
            _glut_rand(p, r, 20, self.panel.farben, self.panel._fluss, 1.4)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(THEME["rand"]), 1.0))
            p.drawRoundedRect(r, 20, 20)
        p.end()


class _Eingabe(QPlainTextEdit):
    senden = Signal()

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.senden.emit()
            return
        super().keyPressEvent(e)


def _link_oeffnen(url: str) -> None:
    if str(url).lower().startswith("https://"):            # unverschlüsselte Links nicht öffnen
        QDesktopServices.openUrl(QUrl(url))


class _Bild(QLabel):
    def __init__(self, pfad: Path) -> None:
        super().__init__()
        self.pfad = pfad
        pix = QPixmap(str(pfad))
        if pix.isNull():
            self.setText(f"(Bild {pfad.name} ließ sich nicht laden)")
        else:
            self.setPixmap(pix.scaled(QSize(320, 320), Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip(f"{pfad.name} – Klick öffnet")
        self.setStyleSheet("background: transparent; border: none;")

    def mousePressEvent(self, _e) -> None:
        if self.pfad.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"):
            return                                       # nur Bilder öffnen, nie Programme oder Verknüpfungen
        try:
            os.startfile(str(self.pfad))
        except OSError:
            pass


class _Panel(QWidget):
    """Die Karte im Stil der Leiste: Rand im wandernden Verlauf der Ringfarben, Kopf mit Profilbild, Name und Lage
    (+ Neu, ✕), Verlauf mit Sprechblasen (ihre mit Profilbild), Eingabe als Pille mit ➤, runde Knöpfe."""

    geschlossen = Signal()
    neu = Signal()
    senden = Signal()
    screenshot = Signal()
    alles_ok = Signal()
    nemicli = Signal()
    auge = Signal(str)                              # auge · auge_zu · bereich · rahmen, wie an der Randleiste

    def __init__(self, name: str) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(PANEL_BREITE, PANEL_HOEHE)
        self.farben = RING_FARBEN["gruen"]
        self._fluss = 0.0
        self._lage, self._denkt = "ist für dich da", False
        self._pix: QPixmap | None = None
        self._name = name
        self._bildchen: list[_Portraet] = []
        self._letzter = ""                          # Absender der letzten Blase, "" nach allem anderen
        self.setStyleSheet(                                  # vor dem allgemeinen Aussehen der Wache-Fenster
            f"QFrame#karte {{ background: transparent; border: none; }} "
            f"QLabel#name {{ color: {THEME['text']}; font-size: {O._pt(11):.1f}pt; font-weight: bold; }} "
            f"QLabel#status {{ color: {THEME['leise']}; font-size: {O._pt(8.5):.1f}pt; }} "
            f"QPlainTextEdit#eingabe {{ background: transparent; border: none; padding: 6px 2px; "
            f"selection-background-color: {THEME['pink']}; }} "
            f"QPushButton#rund {{ background: {THEME['flaeche2']}; border: 1px solid {THEME['rand']}; "
            f"border-radius: 17px; padding: 0; font-size: {O._pt(11):.1f}pt; }} "
            f"QPushButton#rund:hover {{ background: {THEME['flaeche3']}; border-color: {THEME['cyan']}; }} "
            f"QPushButton#senden {{ background: {THEME['pink']}; color: #ffffff; border: none; border-radius: 17px; "
            f"padding: 0; font-size: {O._pt(11):.1f}pt; }} "
            f"QPushButton#senden:hover {{ background: {THEME['cyan']}; }}")
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        self.karte = QFrame(); self.karte.setObjectName("karte")
        aussen.addWidget(self.karte)
        lay = QVBoxLayout(self.karte)
        lay.setContentsMargins(2, 2, 2, 12)
        lay.setSpacing(8)

        self.kopf = QFrame(); self.kopf.setObjectName("kopf")
        self.kopf.setCursor(QCursor(Qt.CursorShape.SizeAllCursor))
        k = QHBoxLayout(self.kopf); k.setContentsMargins(14, 10, 8, 9); k.setSpacing(10)
        self.portraet = _Portraet(38)
        self.portraet.setzen(None, name)
        namen = QVBoxLayout(); namen.setSpacing(0); namen.setContentsMargins(0, 0, 0, 0)
        self.name = QLabel(name); self.name.setObjectName("name")
        self.status = QLabel(""); self.status.setObjectName("status")   # Lage: ● ist für dich da / denkt nach …
        namen.addWidget(self.name); namen.addWidget(self.status)
        zu = QPushButton("✕"); zu.setObjectName("zu"); zu.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        zu.clicked.connect(self.geschlossen.emit)
        neu = QPushButton("+ Neu"); neu.setObjectName("neu"); neu.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        neu.setToolTip("Neuer Chat – der bisherige Verlauf wird geleert")
        neu.clicked.connect(self.neu.emit)
        self.guthaben = QLabel(""); self.guthaben.setObjectName("status")   # 🎁 Bilder von sich aus
        k.addWidget(self.portraet); k.addLayout(namen); k.addStretch(1)
        k.addWidget(self.guthaben); k.addWidget(neu); k.addWidget(zu)
        lay.addWidget(self.kopf)

        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inhalt = QWidget()
        self.verlauf = QVBoxLayout(self.inhalt)
        self.verlauf.setContentsMargins(12, 2, 12, 8); self.verlauf.setSpacing(4)
        self.verlauf.addStretch(1)
        self.scroll.setWidget(self.inhalt)
        # Wächst der Inhalt, folgt der Verlauf nach unten – wie in jedem Chat.
        bar = self.scroll.verticalScrollBar()
        bar.rangeChanged.connect(lambda _lo, hi: bar.setValue(hi))
        lay.addWidget(self.scroll, 1)

        self.pille = _Pille(self)
        self.pille.setFixedHeight(80)
        pl = QHBoxLayout(self.pille); pl.setContentsMargins(14, 2, 7, 7); pl.setSpacing(6)
        self.eingabe = _Eingabe(); self.eingabe.setObjectName("eingabe")
        self.eingabe.setPlaceholderText(f"Schreib {name} …")
        self.eingabe.setToolTip("Enter sendet, Shift+Enter: neue Zeile")
        self.eingabe.senden.connect(self.senden.emit)
        self.eingabe.installEventFilter(self)                 # Fokus: Rand der Pille glüht
        pl.addWidget(self.eingabe, 1)
        self.los = QPushButton("➤"); self.los.setObjectName("senden")
        self.los.setFixedSize(34, 34)
        self.los.setToolTip("Senden (Enter)")
        self.los.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.los.clicked.connect(self.senden.emit)
        pl.addWidget(self.los, 0, Qt.AlignmentFlag.AlignBottom)
        e = QHBoxLayout(); e.setContentsMargins(12, 0, 12, 0); e.addWidget(self.pille)
        lay.addLayout(e)

        knoepfe = QHBoxLayout(); knoepfe.setContentsMargins(14, 0, 14, 0); knoepfe.setSpacing(8)
        self.knoepfe: list[QPushButton] = []
        for zeichen, tipp, sig in (("📸", "Screenshot anhängen", self.screenshot),
                                   ("🩺", "Alles ok? – kurz die Lage der Wache", self.alles_ok),
                                   ("🖥", "NemiCLI öffnen", self.nemicli)):
            b = QPushButton(zeichen); b.setObjectName("rund")
            b.setFixedSize(34, 34)
            b.setToolTip(tipp)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(sig.emit)
            knoepfe.addWidget(b)
            self.knoepfe.append(b)
        knoepfe.addStretch(1)
        self.augen: dict[str, R.Knopf] = {}
        for n, zeichen, tipp in R.KNOEPFE[:3]:                 # 👁 ＋ Rahmen
            b = R.Knopf(n, zeichen, tipp, self.karte)
            b.clicked.connect(lambda _an=False, n=n: self.auge.emit(n))
            if n == "auge":
                b.lang.connect(lambda: self.auge.emit("auge_zu"))
            knoepfe.addWidget(b)
            self.augen[n] = b
        lay.addLayout(knoepfe)

        self._druck: QPoint | None = None
        self._takt = QTimer(self); self._takt.setInterval(50)  # wandernder Rand und laufende Punkte
        self._takt.timeout.connect(self._ticken)
        self._lage_zeigen()

    # --- Aussehen
    def showEvent(self, e) -> None:
        self._takt.start()
        super().showEvent(e)

    def hideEvent(self, e) -> None:
        self._takt.stop()
        super().hideEvent(e)

    def eventFilter(self, obj, e) -> bool:
        if obj is self.eingabe and e.type() in (e.Type.FocusIn, e.Type.FocusOut):
            self.pille.update()
        return super().eventFilter(obj, e)

    def _ticken(self) -> None:
        self._fluss = (self._fluss + 0.006) % 1.0
        if self._denkt:
            self._lage_zeigen()
        for b in self.augen.values():
            b.farbe = QColor(self.farben[1])
            b.ticken(0.05)
        self.update()
        if self.eingabe.hasFocus():
            self.pille.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        grund = QColor(THEME["nacht"])
        grund.setAlpha(250)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grund)
        p.drawRoundedRect(r, 22, 22)
        _glut_rand(p, r, 22, self.farben, self._fluss)
        p.end()

    def profil_setzen(self, pix: QPixmap | None) -> None:
        """Profilbild für Kopf und Antworten – ohne Bild der Anfangsbuchstabe."""
        self._pix = None if pix is None or pix.isNull() else pix
        for w in [self.portraet, *self._bildchen]:
            w.setzen(self._pix, self._name, self.farben)

    def lage_setzen(self, text: str, farben: tuple[str, str, str], denkt: bool) -> None:
        if farben != self.farben:
            self.farben = farben
            for w in [self.portraet, *self._bildchen]:
                w.farben = farben
                w.update()
        self._lage, self._denkt = text, denkt
        self._lage_zeigen()
        self.update()

    def _lage_zeigen(self) -> None:
        punkte = "." * (1 + int(self._fluss * 6) % 3) if self._denkt else ""
        self.status.setText(f"<span style='color:{self.farben[0]}'>●</span> {self._lage}{punkte}")

    # --- Kopf ziehen
    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.kopf.geometry().contains(e.position().toPoint()):
            self._druck = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e) -> None:
        if self._druck is not None:
            self.move(e.globalPosition().toPoint() - self._druck)

    def mouseReleaseEvent(self, _e) -> None:
        self._druck = None

    # --- Inhalt
    def _anhaengen(self, w: QWidget, rechts: bool = False, wer: str = "") -> None:
        """Eintrag unten anfügen. Nachrichten desselben Absenders (`wer`) rücken zusammen, alles andere bekommt Luft."""
        w.setMaximumWidth(INHALT_BREITE)         # ein zu breiter Kasten schöbe sonst alle Blasen aus dem Bild
        zeile = QHBoxLayout(); zeile.setContentsMargins(0, 0 if wer and wer == self._letzter else 8, 0, 0)
        self._letzter = wer
        if rechts:
            zeile.addStretch(1); zeile.addWidget(w)
        else:
            zeile.addWidget(w); zeile.addStretch(1)
        self.verlauf.insertLayout(self.verlauf.count() - 1, zeile)
        QTimer.singleShot(0, self._runter)

    def _runter(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    @staticmethod
    def _textbreite(text: str, markdown: bool, maximal: int, schrift: QFont | None = None) -> int:
        """So breit wie der Text, höchstens `maximal` – QLabel mit Umbruch rät sonst zu schmal."""
        doc = QTextDocument()
        doc.setDefaultFont(schrift or QApplication.font())
        if markdown:
            doc.setMarkdown(text)
        else:
            doc.setPlainText(text)
        return max(40, min(maximal, math.ceil(doc.idealWidth()) + 6))

    def _groesse_festlegen(self, lbl: QLabel, maximal: int) -> None:
        """Breite und Höhe nach der Schrift aus dem Stylesheet – sonst bricht der Text zu früh um und verliert
        unten Zeilen."""
        lbl.ensurePolished()
        lbl.setFixedWidth(self._textbreite(lbl.text(), False, maximal, lbl.font()))
        lbl.setFixedHeight(lbl.heightForWidth(lbl.width()))

    def nachricht(self, wer: str, text: str, name: str) -> None:
        du = wer == "du"
        folgt = self._letzter == ("du" if du else "sie")      # Name und Profilbild je Gruppe nur einmal
        if not du:
            self._name = name
        blase = QFrame(); blase.setObjectName("blase_du" if du else "blase_sie")
        b = QVBoxLayout(blase); b.setContentsMargins(13, 8, 13, 9); b.setSpacing(3)
        kopf = QLabel("Du" if du else name); kopf.setObjectName("wer_du" if du else "wer_sie")
        lbl = QLabel(); lbl.setObjectName("text")      # Größe nach /schriftgröße (oberflaeche.QSS)
        schrift = _rollen_schrift("du" if du else "ki")
        lbl.setFont(schrift)
        lbl.setTextFormat(Qt.TextFormat.PlainText if du else Qt.TextFormat.MarkdownText)
        if not du:
            try:
                import pfadschutz                        # Windows-Pfade nicht als Markdown lesen
                text = pfadschutz.schuetzen(text)
            except ImportError:
                pass
        lbl.setText(text)
        lbl.setWordWrap(True)
        lbl.setFixedWidth(self._textbreite(text, not du, int(PANEL_BREITE * 0.78) - (28 if du else 60), schrift))
        lbl.setOpenExternalLinks(False)                  # nur http(s) öffnen – file:// könnte Programme starten
        lbl.linkActivated.connect(_link_oeffnen)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                    | Qt.TextInteractionFlag.LinksAccessibleByMouse)
        if not folgt:
            b.addWidget(kopf)
        b.addWidget(lbl)
        if du:
            self._anhaengen(blase, rechts=True, wer="du")
            return
        zeile = QWidget()                                    # ihre Antwort: Profilbild unten neben der Blase
        z = QHBoxLayout(zeile); z.setContentsMargins(0, 0, 0, 0); z.setSpacing(6)
        bildchen = _Portraet(26)
        bildchen.setzen(self._pix, name, self.farben)
        if folgt and self._bildchen:                         # das Bild wandert zur neuesten Blase, der Platz bleibt
            altes = self._bildchen[-1]
            platz = altes.sizePolicy()
            platz.setRetainSizeWhenHidden(True)
            altes.setSizePolicy(platz)
            altes.hide()
        self._bildchen.append(bildchen)
        z.addWidget(bildchen, 0, Qt.AlignmentFlag.AlignBottom)
        z.addWidget(blase)
        self._anhaengen(zeile, wer="sie")

    def hinweis(self, text: str) -> None:
        lbl = QLabel(text); lbl.setObjectName("hinweis"); lbl.setWordWrap(True)
        lbl.setFixedWidth(self._textbreite(text, False, PANEL_BREITE - 40, lbl.font()))
        self._anhaengen(lbl)

    def bild(self, pfad: Path) -> None:
        rahmen = QFrame(); rahmen.setObjectName("blase_sie")
        b = QVBoxLayout(rahmen); b.setContentsMargins(6, 6, 6, 6)
        b.addWidget(_Bild(pfad))
        self._anhaengen(rahmen)

    def plan(self, text: str) -> None:
        """Gelber Kasten mit der Todo-Liste der Runde (erste Zeile = Kopf)."""
        zeilen = text.strip().splitlines()
        rahmen = QFrame(); rahmen.setObjectName("plan")
        b = QVBoxLayout(rahmen); b.setContentsMargins(12, 8, 12, 9); b.setSpacing(3)
        kopf = QLabel(zeilen[0] if zeilen else "🟨 Todo"); kopf.setObjectName("plan_kopf")
        kopf.setTextFormat(Qt.TextFormat.PlainText)
        kopf.setWordWrap(True)
        b.addWidget(kopf)
        rest = "\n".join(zeilen[1:])
        if rest:
            lbl = QLabel(rest)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            b.addWidget(lbl)
        self._anhaengen(rahmen)
        for lbl in rahmen.findChildren(QLabel):          # erst im Fenster steht die Schrift fest
            self._groesse_festlegen(lbl, int(PANEL_BREITE * 0.85) - 26)

    def leeren(self) -> None:
        while self.verlauf.count() > 1:          # der Stretch am Ende bleibt
            _weg(self.verlauf.takeAt(0))
        self._bildchen = []
        self._letzter = ""

    def denkt(self, an: bool) -> None:
        """Während sie arbeitet: „denkt nach“ mit laufenden Punkten; danach setzt die Kugel die Lage neu."""
        if an:
            self._lage = "denkt nach"
        self._denkt = an
        self._lage_zeigen()

    def text_nehmen(self) -> str:
        t = self.eingabe.toPlainText().strip()
        self.eingabe.clear()
        return t


# ================================================================ Der Dirigent

class Kugel:
    """Die Kugel samt Blase und Chatfenster. `stand()` liefert farbe/zahl/text
    (wie beim Tray), `chat(text, bilder)` ist die Coroutine für das Gespräch,
    `sichtbar()` sagt, ob die Kugel gerade gezeigt werden soll.
    Im Hauptthread anlegen, `laufen()` blockiert; aus anderen Threads nur
    `im_gui(...)`, `stop()`, `blase_spaeter(...)`."""

    def __init__(self, *, stand, chat, schleife: asyncio.AbstractEventLoop, sichtbar,
                 name: str, nutzer: str, nemicli_oeffnen, screenshot, chat_neu=None, name_von=None,
                 erinnerungen: bool = False, leben: bool = False, musik: bool = False, melden=None,
                 zuschauen=None, frage_taste: bool = False, wache_oeffnen=None,
                 form: bool = False):
        """name_von: liefert den Namen der gerade aktiven Persönlichkeit (Wechsel zur Laufzeit).
        erinnerungen/leben/musik schaltet der Wache-Dienst ein (Erinnerungen abholen, Desktop-Leben,
        Pegel des Lautsprechers); melden(titel, text) zeigt einen Hinweis neben der Uhr.
        zuschauen(text, pfad): Coroutine für den Blick aufs Spiel (lebendig.py); frage_taste: systemweites
        Tastenkürzel (Config kugel_frage_taste) öffnet das Chatfenster; wache_oeffnen: Knopf 🛡 der Randleiste;
        form: Austausch mit dem Terminal-Fenster (kugelform.py) – es wird zur Kugel und zurück."""
        self.app = O.anwendung()
        self._stand = stand
        self._chat = chat
        self._chat_neu = chat_neu
        self._loop = schleife
        self._sichtbar = sichtbar
        self.name = name
        self.nutzer = nutzer
        self._name_von = name_von
        self._name_takt = 0
        self._nemicli = nemicli_oeffnen
        self._screenshot = screenshot

        self.fenster = _Kugelfenster()
        self.fenster.buchstabe = (name[:1] or "N").upper()
        self.fenster.geklickt.connect(self._klick)
        self.fenster.doppelt.connect(self._zum_terminal)
        self._form: dict = {}                        # letzter Stand des Terminal-Fensters (kugelform)
        self._form_ort: tuple | None = None
        self._terminal_gestartet = 0.0
        self.fenster.verweilt.connect(lambda: self._feld_zeigen(aktiv=False))
        self._feld: _Feld | None = None
        self._feld_klick = False                     # per Klick geöffnet: zweiter Klick klappt es ein
        self._wartend: list[str] = []                # im Feld getippt, während sie noch antwortet
        self._feld_takt = QTimer()
        self._feld_takt.setInterval(400)
        self._feld_takt.timeout.connect(self._feld_pruefen)
        self._feld_weg_zaehler = 0
        self.fenster.gezogen.connect(self._gezogen)
        self.fenster.abgelegt.connect(self._abgelegt)
        self.fenster.gestreichelt.connect(self._gestreichelt)
        self.fenster.gestupst.connect(lambda: self._reagieren("stupsen"))
        self.fenster.beruehrt.connect(self._reagieren)
        self.fenster.knopf.connect(self._randknopf)
        self._wache_oeffnen = wache_oeffnen
        self._antwortet = False                            # antwortet gerade dem Nutzer
        self._zuletzt_geredet = 0.0
        self._auge = A.Auge()                              # nach jedem Start zu
        self._rahmen_an = True
        self._rahmen: R.Rahmen | None = None
        self._zeichen: R.Zeichen | None = None
        self._auswahl: R.Auswahl | None = None
        self._auge_takt = QTimer()                         # der Rahmen folgt dem Fenster
        self._auge_takt.setInterval(120)
        self._auge_takt.timeout.connect(self._rahmen_folgen)
        self._zuschauen = zuschauen
        self._reaktion: tuple[Path, float] | None = None   # kurzes Motiv nach einer Berührung
        self._taet = L.Taetigkeit()
        self._taet_bild: Path | None = None
        self._spiel: str | None = None                     # Spiel im Vordergrund
        self._naechstes_zuschauen = time.time() + 120
        self._nacht_geprueft = 0.0
        self._getippt = 0.0
        self._taste_offen = False                          # Chatfenster über das Tastenkürzel geöffnet
        self._gezeigtes_bild: Path | None | str = ""
        self._taste = None
        if frage_taste:
            taste = str(L._config().get("kugel_frage_taste", L.TASTE) or "")
            if taste and taste.lower() != "aus":
                self._taste = L.Tastenkuerzel(taste, lambda: O.im_gui(self._frage_taste))
                if not self._taste.starten():
                    print(f"Kugel: {self._taste.fehler}")
                    self._taste = None
        self._erinnerungen = erinnerungen
        self._leben = leben
        self._melden = melden
        self._leben_an = self._musik_an = False
        self._ausflug: dict | None = None
        self._flug: QPropertyAnimation | None = None
        self._naechster_ausflug = time.time() + random.uniform(*AUSFLUG_ALLE_MIN) * 60
        self._naechstes_gaehnen = 0.0
        self._pegel = None
        self._gespuer = None
        if musik:
            from . import klang
            self._pegel, self._gespuer = klang.Pegelmesser(), klang.Musikgespuer()
            self._pegel.starten()
        self._naechster_musik_moment = time.time() + 10 * 60
        self._letztes_stueck: tuple | None = None
        self._ankuendigung_bis = 0.0
        self._blase: _Blase | None = None
        self._blase_bis = 0.0
        self._panel: _Panel | None = None
        self._anhaenge: list[Path] = []
        self._beschaeftigt = False
        self._schleife_dran = True                   # bewegtes Porträt darf in dieser Arbeitsphase starten
        self._film_stand: tuple[str, float, Path | None] | None = None
        self._gezeigt = False
        self._versteckt_fuer_foto = False
        self._farbe = "gruen"
        self._naechster_gruss = self._gruss_zeit()
        self._rot_naechste = 0.0                     # Erinnerungsblase bei Rot
        self._naechster_impuls = self._impuls_zeit()
        self._naechste_ueberraschung = time.time() + GUTHABEN_PRUEFEN_S
        self._ueberraschung_laeuft = False
        self._ueberraschung_zuletzt = ""             # „14:05 ein Bild gemalt“ – für das Controllcenter
        self._guthaben_gemeldet: tuple[float, tuple] = (0.0, ())
        self._lage_text = ""
        zuletzt = zuletzt_lesen()                    # war der Rechner aus? Dann zählt die Zeit seitdem
        self._weg_seit: float | None = (zuletzt if zuletzt and time.time() - zuletzt >= ANKOMMEN_AB_S
                                        else None)
        self._letzter_takt = time.time()
        self._zuletzt_gemerkt = 0.0
        self._sicherung_versucht = 0.0
        self._verlauf = verlauf_laden(name)
        gruesse(name, nutzer)                        # legt Wache/gruesse.md mit Vorgaben an
        # Steuerung durch die Persönlichkeit (Wache/kugel_zustand.json): was beim Start schon
        # drinsteht (Stimmung, Größe, versteckt, Lage) gilt; alte Blasen/Gesten werden nicht nachgeholt.
        z = steuerung.lesen()
        self._gesteuert = {"sagen": float(z.get("sagen_zeit") or 0), "bewegung": float(z.get("bewegung_zeit") or 0),
                       "lage": 0.0, "stimmung": None, "groesse": None, "bild_pfad": None, "outfit": None,
                       "bewegt": float(z.get("bewegt_zeit") or 0)}
        self._versteckt = bool(z.get("versteckt"))
        self._zustand_anwenden(z)
        self.fenster.move(*self._lage_laden())
        self._rand_laden()
        self._auge_anzeigen()

        self._puls = QTimer(); self._puls.setInterval(PULS_MS)
        # Der Vorgabe-Zeitgeber rastet unter Windows auf 15,6 ms: aus 33 ms werden 32 bis 62 – sichtbares Ruckeln
        self._puls.setTimerType(Qt.TimerType.PreciseTimer)
        self._puls.timeout.connect(self._tick)
        self._takt = QTimer(); self._takt.setInterval(1500); self._takt.timeout.connect(self._takt_tick)
        self._puls.start(); self._takt.start()
        self._form_takt: QTimer | None = None
        if form:
            self._form_takt = QTimer(); self._form_takt.setInterval(FORM_MS)
            self._form_takt.timeout.connect(self._form_pruefen)
            self._form_takt.start()
        QTimer.singleShot(0, self._takt_tick)

    # ------------------------------------------------------------- Form: Terminal <-> Kugel

    def _ist_form(self) -> bool:
        return self._form.get("form") == "kugel"

    def _form_pruefen(self) -> None:
        """Terminal zur Kugel geworden oder wieder Fenster? Dazu melden, wo die Kugel sitzt."""
        if not shiboken6.isValid(self.fenster):
            self._form_takt.stop()
            return
        import kugelform
        try:
            erlaubt = bool(self._stand().get("kugel", True))
        except Exception:
            erlaubt = True
        k = self.fenster.kopf_feld()
        ort = (k.center().x(), k.center().y(), self.fenster.groesse) if erlaubt else None
        if ort != self._form_ort and self.fenster._druck is None:
            if ort is None:
                kugelform.kugel_weg()
                self._form_ort = None
            elif kugelform.kugel_melden(*ort):
                self._form_ort = ort
        alt, neu = self._form, kugelform.fenster() or {}
        self._form = neu
        war, ist = alt.get("form") == "kugel", self._ist_form()
        if war != ist:
            self._takt_tick()                       # sofort zeigen oder Platz machen, nicht erst im nächsten Takt
            if ist and self._gezeigt:
                self.fenster.welle()
            return
        if not ist or alt.get("pid") != neu.get("pid"):
            return
        if neu.get("frage") and not alt.get("frage"):
            self.fenster.bewegen("huepfen")
            self.blase("❓ Im Terminal wartet eine Frage auf dich.\nDoppelklick öffnet es.", 60)
        elif alt.get("arbeitet") and not neu.get("arbeitet"):
            self.fenster.welle()
            self.blase("✅ Im Terminal ist die Antwort fertig.\nDoppelklick öffnet es.", 20)

    def _zum_terminal(self) -> None:
        """Doppelklick: das Terminal-Fenster holen – läuft keins, eins starten."""
        self._feld_weg()
        self._blase_weg()
        import kugelform
        if (f := kugelform.fenster()) is not None:
            _vordergrund_erlauben(int(f["pid"]))
            kugelform.holen(int(f["pid"]))
            return
        if _terminal_offen():                       # läuft ohne eigenes Fenster (fremde Konsole)
            self.blase("Das Terminal ist schon offen.", 6)
            return
        if time.time() - self._terminal_gestartet < TERMINAL_START_S:
            return
        self._terminal_gestartet = time.time()
        kugelform.holen(0)
        self.fenster.bewegen("huepfen")
        self.blase("🖥 Das Terminal öffnet sich …", 6)
        self._nemicli()

    # ------------------------------------------------------------- Takt

    def _tick(self) -> None:
        if not shiboken6.isValid(self.fenster):     # Fenster schon zerstört: Takt beenden statt Fehler je Bild
            self._puls.stop()
            self._takt.stop()
            return
        self.fenster.beschaeftigt = (self._beschaeftigt or steuerung.im_hintergrund()
                                     or time.time() < self._ankuendigung_bis
                                     or (self._ist_form() and bool(self._form.get("arbeitet"))))
        if self._gespuer is not None:
            self._gespuer.fuettern(self._pegel.wert, time.time())
        if self._gezeigt or self.fenster.schleife_laeuft:      # versteckt: nur eine laufende Schleife beenden
            self._film_pflegen()
        if self._gezeigt:
            self.fenster.takt()
        ms = self._puls_ms()
        if self._puls.interval() != ms:
            self._puls.setInterval(ms)

    def _puls_ms(self) -> int:
        """Langsamer Bildtakt, wenn nichts Schnelles zu zeigen ist – spart Rechenzeit im Dauerbetrieb."""
        f = self.fenster
        if f.schleife_laeuft or getattr(f, "_film", None) is not None:
            return PULS_MS
        if not self._gezeigt:
            return PULS_VERSTECKT_MS
        if (f.schlaeft and not f.beschaeftigt and not f.schwebt and not f.ablage and f._druck is None
                and f.arbeit == 0.0):
            return PULS_SCHLAF_MS
        return PULS_MS

    def _film_pflegen(self) -> None:
        """Bewegtes Porträt beim Arbeiten in Schleife (ein Versuch je Arbeitsphase); danach klingt es aus und
        das Bild kommt weich zurück. Versteckt oder im Schlaf läuft nichts."""
        f = self.fenster
        sichtbar = f.isVisible() and not f.schlaeft
        if not f.beschaeftigt:
            self._schleife_dran = True
            if f.schleife_laeuft and sichtbar:
                f.film_ausklingen()
            elif f.schleife_laeuft:
                f.film_stoppen()
            return
        if not sichtbar:
            if f.schleife_laeuft:
                f.film_stoppen()
            return
        if self._schleife_dran and f._film is None:
            self._schleife_dran = False
            if (film := self._schleifen_film()) is not None:
                f.film_starten(film, self._nach_film, schleife=True)

    def _schleifen_film(self) -> Path | None:
        """Neuestes rundes bewegtes Porträt der Persönlichkeit; der Ordner wird höchstens alle 30 s gelesen."""
        jetzt = time.time()
        st = self._film_stand
        if st is None or st[0] != self.name or jetzt - st[1] > FILM_SUCHE_S:
            st = self._film_stand = (self.name, jetzt, steuerung.bewegtes_portraet(self.name))
        return st[2]

    def _zustand_anwenden(self, z: dict) -> None:
        """Was die Persönlichkeit über die Aktion `kugel` will – nur Neues wird umgesetzt."""
        st = self._gesteuert
        stimmung = str(z.get("stimmung") or "")
        if z.get("wer") not in (None, "", self.name, "Persönlichkeit"):
            stimmung = ""                          # Stimmung einer anderen Persönlichkeit gilt hier nicht
        if self.fenster.beschaeftigt and stimmung != "kugel":
            stimmung = "denkt"                     # während sie denkt: das Denk-Bild, falls es eins gibt
        try:
            g = int(z.get("groesse") or GROESSE)
        except (TypeError, ValueError):
            g = GROESSE
        if g != st["groesse"]:
            st["groesse"] = g
            self.fenster.groesse_setzen(g)
        if stimmung != st["stimmung"] or z.get("outfit_zeit") != st["outfit"]:
            st["stimmung"], st["outfit"] = stimmung, z.get("outfit_zeit")
            pfad = None
            if stimmung != "kugel":
                da = steuerung.bilder(self.name)
                pfad = da.get(stimmung) or da.get("")
            if pfad != st["bild_pfad"]:
                st["bild_pfad"] = pfad
        self._bild_anzeigen()
        self._versteckt = bool(z.get("versteckt"))
        t = float(z.get("bewegung_zeit") or 0)
        if t > st["bewegung"]:
            st["bewegung"] = t
            self.fenster.bewegen(str(z.get("bewegung") or ""))
        t = float(z.get("bewegt_zeit") or 0)
        if t > st["bewegt"] and z.get("bewegt"):
            st["bewegt"] = t
            if z.get("wer") in (None, "", self.name, "Persönlichkeit") and time.time() - t < 120:
                self.fenster.film_starten(Path(z["bewegt"]), self._nach_film,
                                          runden=int(z.get("bewegt_runden") or 2), ton=z.get("bewegt_ton") or None)
        t = float(z.get("sagen_zeit") or 0)
        if t > st["sagen"] and z.get("sagen"):
            st["sagen"] = t
            if self._panel is None:
                self.blase(str(z["sagen"]), float(z.get("sagen_sekunden") or 10))
        t = float(z.get("lage_zeit") or 0)
        if t > st["lage"]:
            st["lage"] = t
            if self.fenster.rand:                  # angedockt hat der Nutzer sie: dort bleibt sie
                pass
            elif z.get("ecke"):
                self._in_ecke(str(z["ecke"]))
            elif isinstance(z.get("position"), list) and len(z["position"]) == 2:
                g = _schirm(QPoint(int(z["position"][0]), int(z["position"][1])))
                x = max(g.left(), min(int(z["position"][0]), g.right() - self.fenster.width()))
                y = max(g.top(), min(int(z["position"][1]), g.bottom() - self.fenster.height()))
                self.fenster.move(x, y)
                self._gezogen()

    def _nach_film(self) -> None:
        self._gezeigtes_bild = ""
        self._bild_anzeigen()

    def _bild_anzeigen(self) -> None:
        """Welches Bild die Kugel zeigt: eine kurze Reaktion vor allem; was die Persönlichkeit gewählt hat
        (Stimmung) vor der Tätigkeit am PC; sonst das Grundbild."""
        if self.fenster._film is not None:
            return
        st = self._gesteuert
        pfad = st["bild_pfad"]
        if self._reaktion is not None and st["stimmung"] != "denkt":     # beim Denken das Denk-Bild
            if time.time() < self._reaktion[1]:
                pfad = self._reaktion[0]
            else:
                self._reaktion = None
        if self._reaktion is None and not st["stimmung"] and self._taet_bild is not None:
            pfad = self._taet_bild
        if pfad != self._gezeigtes_bild:
            self._gezeigtes_bild = pfad
            self.fenster.bild_setzen(pfad)

    def _motiv(self, art: str) -> Path | None:
        """Gemaltes Motiv zu einer Reaktion oder Tätigkeit (lebendig.REAKTION) – None, wenn es keins gibt."""
        try:
            import kugelmotive
            jetzt = time.time()
            stand = getattr(self, "_motiv_stand", None)
            if stand is None or stand[0] != self.name or jetzt - stand[1] > 30:   # Ordner nicht in jedem Takt lesen
                stand = self._motiv_stand = (self.name, jetzt, steuerung.bilder(self.name))
            da = stand[2]
            k = kugelmotive.finden(L.REAKTION.get(art, art), list(da), kugelmotive.eigene_namen(self.name))
            return da.get(k) if k else None
        except Exception:
            return None

    def _reagieren(self, art: str) -> None:
        """Berührung (stupsen · sanft · schwindelig) oder Tippen im Chatfenster: Geste, kurz ein passendes Motiv."""
        if not self._leben_an or self.fenster._film is not None:
            return
        self.fenster.schlaeft = False
        if art == "stupsen":
            self.fenster.bewegen("huepfen")
        elif art == "schwindelig":
            self.fenster.bewegen("wackeln")
            self.fenster.funken()
        elif art == "sanft":
            self.fenster.herzen()
        if (pfad := self._motiv(art)) is not None:
            self._reaktion = (pfad, time.time() + L.REAKTION_S.get(art, 4.0))
            self._bild_anzeigen()

    def _in_ecke(self, ecke: str) -> None:
        g = _schirm(self.fenster.geometry().center())
        w, h = self.fenster.width(), self.fenster.height()
        x = {"oben_links": g.left() + 24, "unten_links": g.left() + 24,
             "mitte": g.center().x() - w // 2}.get(ecke, g.right() - w - 24)
        y = {"oben_links": g.top() + 24, "oben_rechts": g.top() + 24,
             "mitte": g.center().y() - h // 2}.get(ecke, g.bottom() - h - 60)
        self.fenster.move(x, y)
        self._gezogen()

    def _name_pruefen(self) -> None:
        """Hat der Nutzer die Persönlichkeit gewechselt? Dann Name, Bilder und Verlauf der neuen."""
        self._name_takt += 1
        if self._name_von is None or self._name_takt % 10:
            return
        try:
            neu = str(self._name_von() or "").strip()
        except Exception:
            return
        if not neu or neu == self.name:
            return
        if self._beschaeftigt:                       # die laufende Antwort gehört noch in den Verlauf der bisherigen
            self._name_takt -= 1                     # im nächsten Takt wieder schauen
            return
        self._panel_schliessen()
        self._blase_weg()
        self._feld_weg()
        self._wartend = []
        self.name = neu
        self.fenster.buchstabe = (neu[:1] or "N").upper()
        self._verlauf = verlauf_laden(neu)
        self._gesteuert.update(stimmung=None, bild_pfad="")   # Bild neu wählen, auch wenn es keins gibt

    def _takt_tick(self) -> None:
        try:
            self._name_pruefen()
            self._naechste_senden()
            s = self._stand()
            self._farbe = s.get("farbe", "gruen")
            self.fenster.farbe = self._farbe
            self._lage_text = str(s.get("text", ""))
            self._guthaben_zeigen()
            self._feld_lage()
            self._denkblase_auffrischen()
            try:
                self._zustand_anwenden(steuerung.lesen())
            except Exception:
                pass
            # „versteckt“ der Persönlichkeit wartet, solange der Nutzer im Fenster mit ihr redet
            versteckt = self._versteckt and self._panel is None and not self._ist_form()
            soll = ((bool(self._sichtbar()) or (self._taste_offen and self._panel is not None))
                    and not self._versteckt_fuer_foto and not versteckt)
            if soll and not self._gezeigt:
                self.fenster.show()
                self._gezeigt = True
            elif not soll and self._gezeigt:
                self.fenster.hide()
                self._gezeigt = False
                self._blase_weg()
                self._feld_weg()
                self._auge_schliessen()
                if self._panel is not None and not self._versteckt_fuer_foto:
                    self._panel_schliessen()
            self._ankommen_pruefen(s)
            self._chats_sichern()
            self._leben_an = self._leben and schalter("kugel_leben", True)
            self._musik_an = self._gespuer is not None and schalter("kugel_musik", True)
            try:
                self._erinnerungen_pruefen()
            except Exception:                            # hielte sonst alles Folgende in jedem Takt auf
                pass
            self._vorne_pruefen()
            self.fenster.an_kante_halten()
            if self._gezeigt:
                self._gruss_pruefen(s)
                self._impuls_pruefen(s)
                self._ueberraschung_pruefen(s)
                self._leben_pruefen(s)
                self._lebendig_pruefen(s)
                self._spiel_pruefen(s)
                self._auge_pruefen(s)
                self._musik_pruefen(s)
            elif s.get("kugel", True) and _terminal_offen():      # weicht nur dem Terminal: das Bild kommt in den Chat
                self._ueberraschung_pruefen(s)
            else:
                self._guthaben_melden("Die Kugel ist ausgeblendet")
            self._zeichen_pruefen()
            if self._blase is not None and time.time() > self._blase_bis:
                self._blase_weg()
        except Exception:
            pass

    # ------------------------------------------------------------- Bewegen

    def _gezogen(self) -> None:
        self._ausflug = None                        # wer sie verschiebt, bestimmt ihr neues Zuhause
        if self._flug is not None:
            self._flug.stop()
            self._flug = None
        self._panel_platzieren()
        self._feld_platzieren()
        self._blase_platzieren()
        if self.fenster._druck is None:             # beim Ziehen erst nach dem Loslassen speichern
            self._lage_speichern()

    def _lage_laden(self) -> tuple[int, int]:
        g = _schirm(QCursor.pos())
        try:
            d = json.loads(LAGE_DATEI.read_text(encoding="utf-8"))
            x, y = int(d["x"]), int(d["y"])
            g = _schirm(QPoint(x, y))
            return (max(g.left(), min(x, g.right() - self.fenster.width())),
                    max(g.top(), min(y, g.bottom() - self.fenster.height())))
        except Exception:
            return g.right() - self.fenster.width() - 24, g.bottom() - self.fenster.height() - 60

    def _lage_speichern(self) -> None:
        try:
            f = self.fenster
            d = {"x": f.x(), "y": f.y()}
            if f.rand:
                m = f.mapToGlobal(f.kopf().toPoint())
                d.update(rand=f.rand, entlang=m.x() if f.rand == "oben" else m.y())
            LAGE_DATEI.parent.mkdir(parents=True, exist_ok=True)
            LAGE_DATEI.write_text(json.dumps(d), encoding="utf-8")
        except OSError:
            pass

    def _rand_laden(self) -> None:
        """War sie zuletzt angedockt, ist sie es nach dem Start wieder."""
        try:
            d = json.loads(LAGE_DATEI.read_text(encoding="utf-8"))
            if d.get("rand") in ("links", "rechts", "oben"):
                self.fenster.andocken(d["rand"], int(d["entlang"]), animiert=False)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    # ------------------------------------------------------------- Blase / Grüße

    def _gruss_zeit(self) -> float:
        return time.time() + random.uniform(2.5, 7.0) * 3600

    def _gruss_pruefen(self, s: dict) -> None:
        jetzt = time.time()
        if s.get("farbe") == "rot":
            # Erinnerung höchstens alle 30 min, nicht bei offenem Fenster – und nicht über eine
            # Blase, die die Persönlichkeit gerade selbst geschrieben hat.
            eigene = self._gesteuert["sagen"] + 1800
            if jetzt >= max(self._rot_naechste, eigene) and self._panel is None:
                self.blase("Ich hab was gefunden – klick mich. 🔴", 12)
                self.fenster.bewegen("huepfen")
                self._rot_naechste = jetzt + 1800
            return
        if jetzt < self._naechster_gruss:
            return
        self._naechster_gruss = self._gruss_zeit()
        stunde = datetime.now().hour
        if s.get("farbe") != "gruen" or stunde < 8 or stunde >= 23 or impuls_an():
            return
        gruss = random.choice(gruesse(self.name, self.nutzer))
        self._ankuendigen(lambda: self.blase(gruss, 9))

    # ------------------------------------------------------------- Freier Moment

    def _impuls_zeit(self) -> float:
        return time.time() + random.uniform(1.0, 3.0) * 3600

    def _impuls_pruefen(self, s: dict) -> None:
        if not impuls_an() or time.time() < self._naechster_impuls:
            return
        self._naechster_impuls = self._impuls_zeit()
        stunde = datetime.now().hour
        if (self._chat is None or self._beschaeftigt or self._panel is not None
                or s.get("farbe") != "gruen" or stunde < 8 or stunde >= 23 or vollbild()):
            return
        self._impuls_starten(impuls_text(self.name) + _vram_zeile(), ins_chat=True)

    def _ueberraschung_pruefen(self, s: dict) -> None:
        """Guthaben für Bilder (Controllcenter › Guthaben): frühestens nach dem eingestellten Abstand ein Bild von
        sich aus – nur, wenn Guthaben da ist und kein fremdes Programm die Grafikkarte belegt; sonst gleich wieder
        schauen. Offene Alarme (gelb) halten sie nicht auf, ein echter Alarm oder eine stehende Wache schon."""
        jetzt = time.time()
        if (g := _guthaben()) is None:
            return
        if jetzt < self._naechste_ueberraschung:
            self._guthaben_melden(self._guthaben_gemeldet[1][0] if self._guthaben_gemeldet[1] else "")
            return
        self._naechste_ueberraschung = jetzt + GUTHABEN_PRUEFEN_S
        try:
            if not g.an():
                return
            grund = self._ueberraschung_grund(s)
            anzahl = g.verfuegbar()
            abstand = g.stand()["abstand_min"] * 60
        except Exception:
            return
        if grund:
            self._guthaben_melden(grund)
            return
        self._naechste_ueberraschung = jetzt + abstand
        self._ueberraschung_laeuft = True
        self._guthaben_melden("")
        self._impuls_starten(ueberraschung_text(self.name, anzahl) + _vram_zeile(), ins_chat=True)
        self._ueberraschung_laeuft = self._beschaeftigt      # Start misslungen: keine Runde offen

    def _ueberraschung_grund(self, s: dict) -> str:
        """Warum gerade kein Bild von sich aus kommt – leer, wenn nichts im Weg steht."""
        farbe = s.get("farbe")
        if self._chat is None:
            return "Die Kugel ist noch nicht bereit"
        if self._beschaeftigt:
            return "Sie ist gerade beschäftigt"
        if self._panel is not None:
            return "Das Kugel-Fenster ist offen"
        if farbe == "rot":
            return "Die Wache meldet einen echten Alarm"
        if farbe not in ("gruen", "gelb"):
            return "Die Wache ist pausiert oder gestört"
        if not 8 <= datetime.now().hour < 23:
            return "Nachtruhe von 23 bis 8 Uhr"
        if vollbild():
            return "Ein Programm läuft im Vollbild"
        import vonsichaus
        ok, grund = vonsichaus.bild_erlaubt()            # Guthaben, fremde Programme, freier Grafikspeicher
        return "" if ok else grund

    def _guthaben_melden(self, grund: str) -> None:
        """Lage für das Controllcenter: sofort bei Änderung, sonst einmal je Minute als Lebenszeichen."""
        if (g := _guthaben()) is None:
            return
        jetzt = time.time()
        neu = (grund, 0.0 if grund else self._naechste_ueberraschung, self._ueberraschung_zuletzt)
        if neu == self._guthaben_gemeldet[1] and jetzt - self._guthaben_gemeldet[0] < GUTHABEN_PRUEFEN_S:
            return
        self._guthaben_gemeldet = (jetzt, neu)
        g.lage_melden(*neu)

    def _guthaben_zeigen(self) -> None:
        """Guthaben im Hinweis der Kugel und im Kopf des Kugel-Fensters."""
        text = ""
        try:
            if (g := _guthaben()) is not None:
                s = g.stand()
                text = f"🎁 {s['bilder']}" if s["an"] else ""
                self.fenster.setToolTip(f"{self._lage_text}\n🎁 Guthaben: {g.stand_text()}".strip())
        except Exception:
            self.fenster.setToolTip(self._lage_text)
        if self._panel is not None:
            self._panel.guthaben.setText(text)
            self._panel.guthaben.setToolTip("So viele Bilder darf ich noch von mir aus malen" if text else "")

    def _ankommen_pruefen(self, s: dict) -> None:
        """Nach mindestens ANKOMMEN_AB_S ohne Eingabe – oder im Standby, dann ruht dieser Prozess
        und sieht die Pause nur am Zeitsprung – darf die Persönlichkeit den Nutzer begrüßen."""
        jetzt = time.time()
        if jetzt - self._letzter_takt >= ANKOMMEN_AB_S and self._weg_seit is None:
            self._weg_seit = self._letzter_takt
        self._letzter_takt = jetzt
        leer = leerlauf_s()
        if leer < 60 and jetzt - self._zuletzt_gemerkt >= 60:
            self._zuletzt_gemerkt = jetzt
            zuletzt_schreiben(jetzt)
        if leer >= ANKOMMEN_AB_S:
            self._weg_seit = min(self._weg_seit or jetzt, jetzt - leer)
            return
        if self._weg_seit is None or leer > 60 or self._chat is None:     # Chat noch nicht bereit: gleich nochmal
            return
        weg = jetzt - self._weg_seit
        self._weg_seit = None
        if (not ankommen_an() or not self._gezeigt or self._beschaeftigt
                or self._panel is not None or s.get("farbe") == "rot" or vollbild()
                or not 5 <= datetime.now().hour < 23):
            return
        self._naechster_impuls = self._impuls_zeit()       # danach nicht gleich der nächste Moment
        self._naechster_gruss = self._gruss_zeit()
        self._impuls_starten(ankommen_text(self.name, weg))

    def _chats_sichern(self) -> None:
        """Im Vollbild (Spiel, Film) die Chat-Datenbank sichern, wenn die letzte Sicherung alt ist –
        höchstens alle 10 Minuten ein Versuch, im Hintergrund."""
        jetzt = time.time()
        if jetzt - self._sicherung_versucht < 600 or not vollbild():
            return
        self._sicherung_versucht = jetzt
        try:
            import chatstore
            import profilordner
            ort = profilordner.ordner("Chats", self.name, anlegen=False)
            if not chatstore.faellig(ort, chatstore.AUTO_STUNDEN):
                return
        except Exception:
            return

        def los():
            try:
                chatstore.sichern(ort)
            except Exception:
                pass
        threading.Thread(target=los, name="nemi-chats-sichern", daemon=True).start()

    def _impuls_starten(self, text: str, ins_chat: bool = False) -> None:
        """Spontane Runde (freier Moment, Ankommen, Musik); `ins_chat`: was sie sagt oder malt, steht auch im
        NemiCLI-Chat – der Gruß beim Ankommen nicht, der gilt dem Moment am Desktop."""
        self._ins_chat = ins_chat
        self._beschaeftigt = True
        self.fenster.beschaeftigt = True
        _spontan(True)                                   # Grafikspeicher-Regel für diese Runde
        try:
            fut = asyncio.run_coroutine_threadsafe(self._chat(text, []), self._loop)
        except Exception:                                # z. B. Schleife beendet: nicht dauerhaft beschäftigt bleiben
            _spontan(False)
            self._beschaeftigt = self.fenster.beschaeftigt = False
            return

        def fertig(f):
            _spontan(False)
            try:
                antwort, bilder, todo = _ergebnis(f.result())
            except Exception:
                antwort, bilder, todo = "", [], ""
            O.im_gui(lambda: self._impuls_antwort(antwort, bilder, todo))

        fut.add_done_callback(fertig)

    def _impuls_antwort(self, antwort: str, bilder: list, todo: str = "") -> None:
        self._beschaeftigt = False
        self.fenster.beschaeftigt = False
        self._zustand_anwenden(steuerung.lesen())
        if antwort.strip() == A.BLIND:                   # nur ein Blick des Auges bekommt diese Antwort
            if self._auge.offen:
                self._auge_schliessen("Ich kann gerade keine Bilder sehen – dafür brauche ich ein Modell mit "
                                      "Bild-Eingang oder mehr freien Grafikspeicher.")
            return
        bilder = [Path(b) for b in bilder]
        _gemalt(len(bilder))                             # Guthaben: jedes Bild von sich aus kostet eins
        ohne_blase = self._ueberraschung_laeuft and not self._gezeigt      # Kugel ausgeblendet: nur in den Chat
        if self._ueberraschung_laeuft:
            self._ueberraschung_laeuft = False
            self._ueberraschung_zuletzt = time.strftime("%H:%M") + (
                " kein Bild gemalt" if not bilder else " ein Bild gemalt" if len(bilder) == 1
                else f" {len(bilder)} Bilder gemalt")
            self._guthaben_melden("")
        text = "" if still(antwort) else antwort.strip()
        if not text and not bilder:
            return
        if todo:
            self._merken({"plan": todo})
        if text:
            self._schreiben("sie", text)
        for b in bilder:
            self._bild_zeigen(b)
        if getattr(self, "_ins_chat", False):
            _im_chat_zeigen(self.name, text, bilder)
        kurz = " ".join(text.split())[:steuerung.SAGEN_MAX] if text else ""
        if self._melden is not None and (not self._gezeigt or leerlauf_s() >= NICHT_DA_S):
            self._melden(self.name, kurz or "🎨 hat dir ein Bild gemalt")      # schaut gerade niemand hin
        if self._panel is not None or ohne_blase:
            return
        self.blase(kurz, 14, bild=bilder[-1] if bilder else None)

    def blase(self, text: str, sekunden: float = 8.0, bild: Path | None = None, titel: str = "") -> None:
        """Kurze Sprechblase neben der Kugel (GUI-Thread), auf Wunsch mit kleinem Bild und Namen darüber."""
        self._blase_weg()
        b = _Blase()
        b.geklickt.connect(self.panel_umschalten)
        b.zeigen(text, ernst=self._farbe == "rot", bild=bild, titel=titel)
        self._blase = b
        self._blase_platzieren()
        self._blase_bis = time.time() + sekunden

    def _ankuendigen(self, zeigen) -> None:
        """Kurz dreht sich der Ring, danach `zeigen` (die Blase) – statt eines Hüpfers."""
        self._ankuendigung_bis = time.time() + ANKUENDIGUNG_S
        self.fenster.beschaeftigt = True
        QTimer.singleShot(int(ANKUENDIGUNG_S * 1000), zeigen)

    def blase_spaeter(self, text: str, sekunden: float = 8.0) -> None:
        """Dasselbe aus einem fremden Thread."""
        O.im_gui(lambda: self.blase(text, sekunden))

    def _blase_platzieren(self) -> None:
        if self._blase is None:
            return
        k = self.fenster.kopf_feld()
        g = _schirm(k.center())
        b = self._blase
        if self.fenster.rand:
            p = self._neben_leiste(b.width(), b.height(), k.center().y() - b.height() // 2)
            b.move(self._feld_frei_halten(p, b.width(), b.height()))
            return
        x = max(g.left(), min(k.right() - RAND - b.width() + 8, g.right() - b.width()))
        oben = min(k.top() + RAND, k.center().y() - FELD_HOEHE // 2)
        y = oben - b.height() - 8                           # über Kugel und Leiste: die Leiste bleibt frei
        if y < g.top():
            y = min(k.bottom() - RAND + 8, g.bottom() - b.height())
        b.move(self._feld_frei_halten(QPoint(x, y), b.width(), b.height()))

    def _feld_frei_halten(self, p: QPoint, w: int, h: int) -> QPoint:
        """Die Blase deckt das offene Eingabefeld nie zu: darunter, darüber, sonst daneben."""
        if self._feld is None or not self._feld.offen:
            return p
        f = self._feld.geometry()
        if not QRect(p.x(), p.y(), w, h).intersects(f):
            return p
        g, kugel = _schirm(f.center()), self.fenster.kopf_feld().adjusted(RAND, RAND, -RAND, -RAND)
        for x, y, hoch in ((p.x(), f.bottom() + 7, True), (p.x(), f.top() - h - 6, True),
                           (f.left() - w - 6, p.y(), False), (f.right() + 7, p.y(), False)):
            passt = g.left() <= x <= g.right() + 1 - w and (not hoch or g.top() <= y <= g.bottom() + 1 - h)
            if passt and not QRect(x, y, w, h).intersects(kugel):
                return QPoint(x, y)
        return p

    def _neben_leiste(self, w: int, h: int, y: int) -> QPoint:
        """Platz für ein Fenster (w × h) neben der Randleiste, auf der Innenseite; `y`: Wunschhöhe."""
        f, l = self.fenster, self.fenster.geometry()
        g = _schirm(l.center())
        if f.rand == "oben":
            x, y = f.kopf_feld().center().x() - w // 2, l.bottom() + 6
        else:
            x = l.right() + 6 if f.rand == "links" else l.left() - w - 6
        return QPoint(max(g.left(), min(x, g.right() - w)), max(g.top(), min(y, g.bottom() - h)))

    def _blase_weg(self) -> None:
        if self._blase is not None:
            try:
                self._blase.close(); self._blase.deleteLater()
            except Exception:
                pass
            self._blase = None

    # ------------------------------------------------------------- Eingabefeld

    def _klick(self) -> None:
        """Klick auf die Kugel: offenes Chatfenster schließen, sonst das Feld zum Tippen (mit Fokus) – ein zweiter
        Klick klappt es wieder ein. (Der Klick selbst nimmt dem Feld den Fokus, darum zählt, wie es aufging.)"""
        if self._panel is not None:
            self._panel_schliessen()
        elif self._feld is not None and self._feld.offen and self._feld_klick:
            self._feld_weg()
        else:
            self._feld_zeigen(aktiv=True)

    def _feld_zeigen(self, aktiv: bool) -> None:
        if not self._gezeigt or self._panel is not None or self.fenster._druck is not None:
            return
        if self._feld is None:
            f = _Feld(self.name)
            f.senden.connect(self._feld_senden)
            f.verlauf.connect(self._feld_zum_verlauf)
            f.zu.connect(self._feld_weg)
            f.eingabe.textEdited.connect(lambda _t: self._tippt())
            self._feld = f
        self._feld.name_setzen(self.name)
        self._feld_lage()
        self._feld_platzieren()
        if not self._feld.offen:
            self.fenster.welle()
        self._feld.aufklappen()
        self._blase_platzieren()                        # eine schon offene Blase macht Platz
        self._feld.raise_()
        if aktiv:
            self._feld.activateWindow()
            self._feld.eingabe.setFocus()
        self._feld_klick = aktiv
        self._feld_weg_zaehler = 0
        self._feld_takt.start()

    def _feld_platzieren(self) -> None:
        if self._feld is None:
            return
        k = self.fenster.kopf_feld()
        g = _schirm(k.center())
        if self.fenster.rand:
            self._feld.anker = "links" if self.fenster.rand == "links" else "rechts"
            self._feld.move(self._neben_leiste(FELD_BREITE, FELD_HOEHE, k.center().y() - FELD_HOEHE // 2))
            return
        x = k.left() + RAND - FELD_BREITE - 4
        self._feld.anker = "rechts"                     # die Kugel sitzt rechts der Leiste
        if x < g.left():
            x = min(k.right() - RAND + 4, g.right() - FELD_BREITE)
            self._feld.anker = "links"
        y = max(g.top(), min(k.center().y() - FELD_HOEHE // 2, g.bottom() - FELD_HOEHE))
        self._feld.move(x, y)

    def _feld_lage(self) -> None:
        """Lage-Zeile von Leiste und Chatfenster nach Kugel-Zustand: denkt, schläft, Lage der Wache."""
        if self._feld is None and self._panel is None:
            return
        f = self.fenster
        if self._beschaeftigt:
            text = taetigkeit.aktuell()
        elif f.schlaeft:
            text = "ruht 🌙"
        else:
            text = {"rot": "⚠ echte Warnung – schau ins Wache-Fenster", "gelb": "offene Hinweise",
                    "grau": "Wache ruht"}.get(f.farbe, "ist für dich da")
        for w in (self._feld, self._panel):
            if w is not None:
                w.lage_setzen(text, f._ring_farben(), self._beschaeftigt)

    def _profil_pix(self) -> QPixmap | None:
        """Grundbild der Persönlichkeit für das Chatfenster – sonst, was die Kugel gerade zeigt."""
        try:
            pfad = steuerung.bilder(self.name).get("")
        except Exception:
            pfad = None
        pix = QPixmap(str(pfad)) if pfad else QPixmap()
        if pix.isNull() and self.fenster._film is None and self.fenster.bild is not None:
            pix = self.fenster.bild
        return None if pix.isNull() else pix

    def _feld_pruefen(self) -> None:
        """Feld klappt ein, wenn die Maus weg ist, nichts getippt wurde und es keinen Fokus hat."""
        f = self._feld
        if f is None or not f.offen:
            self._feld_takt.stop()
            return
        self._feld_lage()
        maus = QCursor.pos()
        ueber = self.fenster.frameGeometry().contains(maus) or f.frameGeometry().contains(maus)
        if ueber or f.eingabe.text().strip() or f.isActiveWindow():
            self._feld_weg_zaehler = 0
            return
        self._feld_weg_zaehler += 1
        if self._feld_weg_zaehler >= 2:
            self._feld_weg()

    def _feld_weg(self) -> None:
        self._feld_takt.stop()
        self._feld_klick = False
        if self._feld is not None:
            self._feld.zuklappen()

    def _feld_zum_verlauf(self) -> None:
        text = self._feld.eingabe.text() if self._feld is not None else ""
        self._feld_weg()
        self._panel_oeffnen()
        if text and self._panel is not None:
            self._panel.eingabe.setPlainText(text)

    def _feld_senden(self, text: str) -> None:
        """Die Leiste bleibt offen. Antwortet sie noch, wartet die Nachricht und geht danach von selbst raus."""
        if self._beschaeftigt:
            self._wartend.append(text)
            self.blase(f"💭 {taetigkeit.aktuell()} …\n\n📨 {len(self._wartend)} "
                       f"{'Nachricht wartet' if len(self._wartend) == 1 else 'Nachrichten warten'}", 300,
                       titel=self.name)
            return
        self.senden(text, aus_feld=True)
        self._feld_lage()
        if self._beschaeftigt:
            self.blase(f"💭 {taetigkeit.aktuell()} …", 300, titel=self.name)

    def _denkblase_auffrischen(self) -> None:
        """Die Blase „💭 denkt nach …“ sagt, was sie gerade wirklich tut."""
        if self._blase is None or not self._beschaeftigt:
            return
        alt = self._blase.label.text()
        kopf, trenner, rest = alt.partition("\n\n")
        if not (kopf.startswith("💭 ") and kopf.endswith(" …")):
            return
        neu = f"💭 {taetigkeit.aktuell()} …{trenner}{rest}"
        if neu != alt:
            self._blase.label.setText(neu)
            self._blase.adjustSize()
            self._blase_platzieren()

    def chat_ruhe_s(self) -> float:
        """Sekunden seit dem letzten Wort des Nutzers an der Kugel; 0, solange sie ihm antwortet."""
        return 0.0 if self._antwortet else time.time() - self._zuletzt_geredet

    # ------------------------------------------------------------- Chatfenster

    def panel_umschalten(self) -> None:
        if self._panel is not None:
            self._panel_schliessen()
        else:
            self._panel_oeffnen()

    def _panel_platzieren(self) -> None:
        if self._panel is None:
            return
        k = self.fenster.kopf_feld()
        g = _schirm(k.center())
        w, h = PANEL_BREITE, PANEL_HOEHE
        if self.fenster.rand:
            self._panel.move(self._neben_leiste(w, h, self.fenster.y()))
            return
        x = k.left() + RAND - w - 12
        if x < g.left():
            x = min(k.right() - RAND + 12, g.right() - w)
        y = max(g.top(), min(k.bottom() - RAND - h, g.bottom() - h))
        self._panel.move(x, y)

    def _panel_oeffnen(self) -> None:
        p = _Panel(self.name)
        p.geschlossen.connect(self._panel_schliessen)
        p.neu.connect(self._neu_klick)
        p.senden.connect(self._senden_klick)
        p.screenshot.connect(self._screenshot_klick)
        p.alles_ok.connect(lambda: self.senden("Alles ok bei dir? Gib mir kurz die Lage der Wache."))
        p.nemicli.connect(self._nemicli)
        p.eingabe.textChanged.connect(self._tippt)
        p.auge.connect(self._randknopf)
        p.profil_setzen(self._profil_pix())
        self._feld_weg()
        self._panel = p
        self._guthaben_zeigen()
        self._auge_knoepfe()
        self._feld_lage()
        self._panel_platzieren()
        p.setWindowOpacity(0.0)                        # blendet weich ein, die Kugel schickt eine Lichtwelle
        p.show()
        p._einblenden = QPropertyAnimation(p, b"windowOpacity", p)
        p._einblenden.setDuration(220)
        p._einblenden.setStartValue(0.0)
        p._einblenden.setEndValue(1.0)
        p._einblenden.setEasingCurve(QEasingCurve.Type.OutCubic)
        p._einblenden.start()
        self.fenster.welle()
        p.hinweis(EINLEITUNG)
        for e in self._verlauf:
            self._eintrag_zeigen(e)
        if self._beschaeftigt:
            p.denkt(True)
        p.eingabe.setFocus()
        p.raise_(); p.activateWindow()
        self._blase_weg()

    def _panel_schliessen(self) -> None:
        if self._panel is not None:
            try:
                self._panel.close(); self._panel.deleteLater()
            except Exception:
                pass
            self._panel = None
            self._anhaenge = []
            self._taste_offen = False

    def _schreiben(self, wer: str, text: str) -> None:
        """Nachrichten kommen in den Verlauf, Hinweise nur ins offene Fenster."""
        if wer in ("du", "sie"):
            self._merken({"wer": wer, "text": text})
        elif self._panel is not None:
            self._panel.hinweis(text)

    def _bild_zeigen(self, pfad: Path) -> None:
        self._merken({"bild": str(pfad)})

    def _merken(self, e: dict) -> None:
        self._verlauf = (self._verlauf + [e])[-VERLAUF_MAX:]
        verlauf_speichern(self._verlauf, self.name)
        self._eintrag_zeigen(e)

    def _eintrag_zeigen(self, e: dict) -> None:
        p = self._panel
        if p is None:
            return
        if e.get("plan"):
            p.plan(str(e["plan"]))
        elif e.get("bild"):
            if Path(e["bild"]).exists():
                p.bild(Path(e["bild"]))
        elif e.get("wer") in ("du", "sie"):
            p.nachricht(e["wer"], str(e.get("text", "")), self.name)

    def _neu_klick(self) -> None:
        """Neuer Chat: Verlauf im Fenster und Gespräch der Persönlichkeit leeren."""
        if self._beschaeftigt:
            self._schreiben("hinweis", f"({self.name} antwortet gerade noch …)")
            return
        self._verlauf = []
        verlauf_speichern(self._verlauf, self.name)
        self._anhaenge = []
        self._wartend = []
        if self._chat_neu is not None:
            asyncio.run_coroutine_threadsafe(self._chat_neu(), self._loop)
        if self._panel is not None:
            self._panel.leeren()
            self._panel.hinweis(EINLEITUNG)
            self._panel.eingabe.setFocus()

    def _senden_klick(self) -> None:
        if self._panel is None:
            return
        if self._beschaeftigt:                         # der Text bleibt in der Eingabe stehen
            self._schreiben("hinweis", f"({self.name} antwortet gerade noch …)")
            return
        text = self._panel.text_nehmen()
        if not text and not self._anhaenge:
            return
        self.senden(text or "Schau dir bitte den Screenshot an.")

    def _screenshot_klick(self) -> None:
        try:
            pfad = self._screenshot()
        except Exception as exc:
            self._schreiben("hinweis", f"Screenshot fehlgeschlagen: {exc}")
            return
        if pfad:
            self._anhaenge.append(Path(pfad))
            self._schreiben("hinweis", f"📸 Screenshot angehängt: {Path(pfad).name} – schreib dazu, "
                                       f"was {self.name} sehen soll, oder drück Enter.")
            self._bild_zeigen(Path(pfad))

    def senden(self, text: str, aus_feld: bool = False) -> None:
        """Nachricht an die Persönlichkeit. Aus dem Feld an der Kugel bleibt das Chatfenster zu, die Antwort kommt
        als Blase; sonst öffnet sich das Chatfenster."""
        if self._beschaeftigt:
            self._schreiben("hinweis", f"({self.name} antwortet gerade noch …)")
            return
        if self._panel is None and not aus_feld:
            self._panel_oeffnen()
        anhaenge, self._anhaenge = self._anhaenge, []
        self._schreiben("du", text)
        self._beschaeftigt = self._antwortet = True
        self._zuletzt_geredet = time.time()
        self.fenster.beschaeftigt = True
        if self._panel is not None:
            self._panel.denkt(True)
        self._zustand_anwenden(steuerung.lesen())          # Denk-Bild, falls vorhanden
        try:
            fut = asyncio.run_coroutine_threadsafe(self._chat(L.spiel_kontext(self._spiel) + text, anhaenge),
                                                   self._loop)
        except Exception as exc:
            self._antwort(f"(Fehler: {exc})", [], "")
            return

        def fertig(f):
            try:
                antwort, bilder, todo = _ergebnis(f.result())
            except Exception as exc:
                antwort, bilder, todo = f"(Fehler: {exc})", [], ""
            O.im_gui(lambda: self._antwort(antwort, bilder, todo))

        fut.add_done_callback(fertig)

    def _antwort(self, antwort: str, bilder: list, todo: str = "") -> None:
        self._beschaeftigt = self._antwortet = False
        self._zuletzt_geredet = time.time()
        self.fenster.beschaeftigt = False
        self.fenster.welle()                           # Antwort ist da: Lichtwelle um die Kugel
        self._feld_lage()
        self._zustand_anwenden(steuerung.lesen())
        if self._panel is not None:
            self._panel.denkt(False)
        if todo:
            self._merken({"plan": todo})
        self._schreiben("sie", antwort.strip() or "(keine Antwort)")
        if self._leben_an:
            self.fenster.bewegen("nicken")             # Antwort ist da
        for b in bilder:
            self._bild_zeigen(Path(b))
        if self._panel is None:                      # Fenster zu (oder Frage aus dem Feld) → Antwort als Blase
            text = antwort.strip() or "Fertig."
            if len(text) > ANTWORT_ZEICHEN:
                text = text[:ANTWORT_ZEICHEN].rstrip() + " …\n\n*(ganz im 💬 Verlauf)*"
            if self._wartend:
                text += "\n\n💭 *denkt über deine nächste Nachricht nach …*"
            self.blase(text, BLASE_ANTWORT_S, bild=Path(bilder[-1]) if bilder else None, titel=self.name)
        if self._wartend:
            QTimer.singleShot(0, self._naechste_senden)

    def _naechste_senden(self) -> None:
        """Wartende Nachricht losschicken, sobald sie frei ist. Auch aus dem Takt: Eine spontane Runde oder ein
        verworfener Blick endet nicht über _antwort."""
        if self._wartend and not self._beschaeftigt:
            self.senden(self._wartend.pop(0), aus_feld=True)

    # ------------------------------------------------------------- Ablegen · Streicheln

    def _abgelegt(self, pfade: list) -> None:
        """Dateien auf die Kugel gezogen: Bilder gehen als Bild mit, alles andere als Pfad."""
        pfade = [Path(p) for p in pfade if Path(p).exists()]
        if not pfade:
            return
        if self._beschaeftigt:
            self.blase(f"{self.name} ist gerade noch beschäftigt – gleich nochmal ablegen.", 6)
            return
        self.fenster.schlaeft = False
        bilder = [p for p in pfade if p.is_file() and p.suffix.lower() in BILD_ENDUNGEN][:4]
        andere = [p for p in pfade if p not in bilder]
        if self._panel is None:
            self._panel_oeffnen()
        for b in bilder:
            self._bild_zeigen(b)
        self._anhaenge.extend(bilder)
        teile = []
        if bilder:
            teile.append("Ich hab dir " + ("ein Bild" if len(bilder) == 1 else f"{len(bilder)} Bilder")
                         + " auf die Kugel gelegt – schau es dir an.")
        if andere:
            teile.append("Ich hab dir das hier auf die Kugel gelegt: " + "; ".join(str(p) for p in andere)
                         + ". Schau es dir an (datei_lesen, bei Ordnern ordner_auflisten) und sag mir kurz, was es ist.")
        self.senden(" ".join(teile))

    def _gestreichelt(self) -> None:
        self.fenster.schlaeft = False
        self.fenster.bewegen("huepfen")

    # ------------------------------------------------------------- Erinnerungen

    def _erinnerungen_pruefen(self) -> None:
        if not self._erinnerungen:
            return
        from . import erinnerungen
        als_kugel = self._ist_form()                 # dann holt das Terminal nur, was für die KI selbst ist
        if erinnerungen.terminal_offen() and not als_kugel:      # ein offenes NemiCLI-Fenster holt sie selbst ab
            return
        faellig = erinnerungen.abholen(nur="nutzer") if als_kugel else erinnerungen.abholen()
        texte = [erinnerungen.meldung(d) for d in faellig]
        if texte:                                    # mehrere fällige: eine Blase, sonst verdeckt die letzte alle
            self.erinnern("\n".join(texte))

    def erinnern(self, text: str) -> None:
        """Fällige Erinnerung zeigen: an der Kugel (Ring dreht sich, dann Blase) oder neben der Uhr."""
        if not self._gezeigt or self._versteckt_fuer_foto:
            if self._melden is not None:
                self._melden("Erinnerung", text)
            return
        self.fenster.schlaeft = False
        self._merken({"wer": "sie", "text": text})
        if self._panel is None:
            self._ankuendigen(lambda: self.blase(text, 45))

    # ------------------------------------------------------------- Fertige Aufgaben

    def aufgabe_fertig(self, e: dict) -> None:
        """Hintergrund-Aufgabe fertig (GUI-Thread): Bilder klein in der Blase, sonst eine kurze Zeile.
        Videos werden nicht gezeigt."""
        titel = str(e.get("titel") or "Aufgabe")
        bilder = bilder_aus(str(e.get("ergebnis") or "")) if e.get("ok") else []
        text = (f"🎨 Fertig: {titel}" if bilder else f"✅ Fertig: {titel}") if e.get("ok") else f"⚠ Gescheitert: {titel}"
        for b in bilder:
            self._bild_zeigen(b)
        if not self._gezeigt:
            if self._melden is not None:
                self._melden("NemiCLI", text)
            return
        if self._panel is not None:
            self._schreiben("hinweis", text)
        else:
            bild = bilder[-1] if bilder else None
            self._ankuendigen(lambda: self.blase(text, 20, bild=bild))

    # ------------------------------------------------------------- Desktop-Leben

    def _leben_pruefen(self, s: dict) -> None:
        if not self._leben_an:
            self.fenster.schlaeft = False
            if self._ausflug is not None:
                self._heimkehren()
            return
        jetzt = time.time()
        leer = leerlauf_s()
        schlafen = (leer >= SCHLAF_AB_S and not self._beschaeftigt and self._panel is None
                    and s.get("farbe") != "rot")
        if schlafen != self.fenster.schlaeft:
            self.fenster.schlaeft = schlafen
            if not schlafen:
                self.fenster.bewegen("huepfen")      # aufgewacht
        stunde = datetime.now().hour
        if (stunde >= 23 or stunde < 5 or L.morgens(stunde)) and not schlafen and jetzt >= self._naechstes_gaehnen:
            if self._naechstes_gaehnen:
                self.fenster.bewegen("gaehnen")
            self._naechstes_gaehnen = jetzt + random.uniform(20, 45) * 60
        if self._ausflug is not None:
            a = self._ausflug
            weg = a["art"] == "kante" and fenster_rechteck(a["hwnd"]) != a["rechteck"]
            if jetzt >= a["bis"] or weg or self._panel is not None or schlafen:
                self._heimkehren()
            return
        if jetzt < self._naechster_ausflug:
            return
        self._naechster_ausflug = jetzt + random.uniform(*AUSFLUG_ALLE_MIN) * 60
        if (self.fenster.rand or self._beschaeftigt or self._panel is not None or self._blase is not None or schlafen
                or s.get("farbe") != "gruen" or leer > 120 or not 8 <= stunde < 23 or vollbild()):
            return
        self._ausflug_starten()

    def _eigene_fenster(self) -> set[int]:
        out = {int(self.fenster.winId())}
        for w in (self._panel, self._blase, self._feld, self._rahmen, self._zeichen, self._auswahl):
            if w is not None:
                out.add(int(w.winId()))
        return out

    def _ausflug_starten(self) -> None:
        f = self.fenster
        heim = f.pos()
        g = _schirm(f.geometry().center())
        ziel, art, vg = None, "", None
        if random.random() < 0.6:
            vg = vordergrund_fenster(self._eigene_fenster())
            if vg is not None:
                schirm = _schirm(QPoint((vg[1][0] + vg[1][2]) // 2, vg[1][1]))
                pos = kante_position(vg[1], f.width(), f.height(),
                                     (schirm.left(), schirm.top(), schirm.right(), schirm.bottom()), random.random())
                if pos is not None:
                    ziel, art = QPoint(*pos), "kante"
        if ziel is None:
            schritt = random.choice((-1, 1)) * random.randint(80, 220)
            x = heim.x() + schritt
            if not g.left() <= x <= g.right() - f.width():
                x = heim.x() - schritt
            ziel, art = QPoint(max(g.left(), min(x, g.right() - f.width())), heim.y()), "spaziergang"
        self._ausflug = {"heim": heim, "bis": time.time() + random.uniform(*AUSFLUG_DAUER_S), "art": art,
                         "hwnd": vg[0] if vg else 0, "rechteck": vg[1] if vg else None}
        f.bewegen("huepfen")
        self._fliegen(ziel)

    def _heimkehren(self) -> None:
        a, self._ausflug = self._ausflug, None
        if a is not None:
            self.fenster.bewegen("huepfen")
            self._fliegen(a["heim"])

    def _fliegen(self, ziel: QPoint) -> None:
        if self._flug is not None:
            self._flug.stop()
        anim = QPropertyAnimation(self.fenster, b"pos")
        anim.setDuration(1100)
        anim.setStartValue(self.fenster.pos())
        anim.setEndValue(ziel)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        anim.valueChanged.connect(lambda _w: (self._blase_platzieren(), self._panel_platzieren()))
        anim.start()
        self._flug = anim

    # ------------------------------------------------------------- Immer vorne

    def _vorne_pruefen(self) -> None:
        """/kugel vorne: über allen Fenstern bleiben – Windows schiebt ein Fenster „immer oben“ hinter ein anderes,
        das sich selbst nach vorn holt; deshalb in jedem Takt erneut. Aus: ein normales Fenster."""
        if not self._gezeigt or self._panel is not None:      # mit offenem Chatfenster bleibt die Ordnung
            return
        vorne = L.vorne_an()
        for w in (self.fenster, self._blase, self._zeichen, self._rahmen):   # jedes Mal: Qt setzt „immer oben“ beim Zeigen neu
            if w is not None:
                L.ganz_vorne(int(w.winId()), vorne)

    # ------------------------------------------------------------- Lebendig

    def _lebendig_pruefen(self, s: dict) -> None:
        """Blick zur Maus, Atem nach Tageszeit, Motiv zur Tätigkeit am PC, nachts der Schlafanzug."""
        f = self.fenster
        f.blick_an = self._leben_an
        if not self._leben_an:
            f.atem, self._taet_bild, self._spiel = 1.0, None, None
            self._bild_anzeigen()
            return
        jetzt = time.time()
        f.atem = L.atem_faktor(datetime.now().hour)
        vg = L.vordergrund(self._eigene_fenster())
        tat = L.taetigkeit(*vg) if vg else None
        self._spiel = tat[1] if tat and tat[0] == "spiel" else (self._spiel if vg is None else None)
        leer = leerlauf_s()
        if tat is None and L.LANGEWEILE_AB_S <= leer < SCHLAF_AB_S and not self._beschaeftigt:
            tat = ("langeweile", "")
        self._taet.fuettern(tat, jetzt)
        stabil = self._taet.stabil(jetzt)
        self._taet_bild = self._motiv(stabil[0]) if stabil and not f.schlaeft else None
        self._bild_anzeigen()
        if jetzt - self._nacht_geprueft >= 60:
            self._nacht_geprueft = jetzt
            self._nacht_outfit()

    def _nacht_outfit(self) -> None:
        """Nachts den Schlafanzug anziehen, wenn sie einen hat; morgens das Outfit von vorher zurück. Einmal je
        Nacht: Zieht jemand sie danach um, bleibt es dabei."""
        try:
            import kugelbilder as KB
            d = KB.outfits(self.name)
            nacht = L.nacht_outfit(d["liste"])
            if nacht is None:
                return
            datei = ORDNER / "kugel_nacht.json"
            try:
                vorher = json.loads(datei.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                vorher = None
            vorher = vorher if isinstance(vorher, dict) else {}
            je = vorher.get("je")                       # je Persönlichkeit; ältere Dateien kennen nur eine
            if not isinstance(je, dict):
                je = {str(vorher["wer"]): {"aktiv": vorher.get("aktiv")}} if vorher.get("wer") else {}
            stand = je.get(self.name)
            stand = stand if isinstance(stand, dict) else None
            jetzt = datetime.now()
            diese = f"{datetime.fromtimestamp(jetzt.timestamp() - 12 * 3600):%Y-%m-%d}"      # über Mitternacht gleich
            if L.nachtzeit(jetzt.hour):
                if d["aktiv"] != nacht and (stand is None or stand.get("nacht") != diese):
                    je[self.name] = {"aktiv": d["aktiv"], "nacht": diese}
                    datei.write_text(json.dumps({"je": je}), encoding="utf-8")
                    KB.outfit_anziehen(self.name, nacht)
                    self._gesteuert["outfit"] = -1              # Bild neu wählen
            elif stand is not None:
                if d["aktiv"] == nacht:                 # noch im Schlafanzug: zurück zu dem von vorher
                    KB.outfit_anziehen(self.name, str(stand.get("aktiv") or ""))
                    self._gesteuert["outfit"] = -1
                del je[self.name]
                if je:
                    datei.write_text(json.dumps({"je": je}), encoding="utf-8")
                else:
                    datei.unlink(missing_ok=True)
        except Exception:
            pass

    def _tippt(self) -> None:
        jetzt = time.time()
        getippt = ((self._panel is not None and self._panel.eingabe.toPlainText().strip())
                   or (self._feld is not None and self._feld.offen and self._feld.eingabe.text().strip()))
        if getippt:
            self._zuletzt_geredet = jetzt
        if jetzt - self._getippt >= L.REAKTION_S["tippt"] and not self._beschaeftigt and getippt:
            self._getippt = jetzt
            self._reagieren("tippt")

    # ------------------------------------------------------------- Spiel-Begleiterin

    def _frage_taste(self) -> None:
        """Tastenkürzel: Chatfenster auf (auch über einem Spiel) – oder zu, wenn es schon offen ist."""
        if self._panel is not None:
            self._panel_schliessen()
            return
        if not self._gezeigt:
            self.fenster.show()
            self._gezeigt = True
        self._taste_offen = True
        self._panel_oeffnen()

    def _spiel_pruefen(self, s: dict) -> None:
        """/kugel zuschauen an: läuft ein Spiel, alle paar Minuten ein Blick auf den Bildschirm."""
        jetzt = time.time()
        if (self._spiel is None or self._zuschauen is None or jetzt < self._naechstes_zuschauen
                or not L.zuschauen_an()):
            return
        self._naechstes_zuschauen = jetzt + L.zuschau_abstand_s()
        if (self._beschaeftigt or self._panel is not None or s.get("farbe") == "rot"
                or leerlauf_s() > 90):                     # Pause oder weg vom Rechner: nicht zuschauen
            return
        import tempfile
        pfad = Path(tempfile.gettempdir()) / "NemiCLI" / f"spiel_{datetime.now():%Y%m%d_%H%M%S}.png"
        try:
            self.verstecken(True)
            time.sleep(0.3)
            bild = O.foto_aufnehmen()
        except Exception:
            return
        finally:
            self.verstecken(False)
        self._zeichen_blitz()
        self._beschaeftigt = True
        self.fenster.beschaeftigt = True

        def vorbereiten():                               # Packen und Prüfen dauern: nicht im GUI-Thread
            try:
                O.foto_speichern(bild, pfad)
                brauchbar = not L.dunkel(pfad)           # exklusives Vollbild: nur Schwarz
            except Exception:
                brauchbar = False
            O.im_gui(lambda: self._spiel_blick(pfad, brauchbar))

        threading.Thread(target=vorbereiten, name="nemi-spielfoto", daemon=True).start()

    def _spiel_blick(self, pfad: Path, brauchbar: bool, text: str | None = None) -> None:
        """Foto an die Sitzung geben; `text`: Auftrag des Auges, sonst der Blick aufs Spiel."""
        if not brauchbar:
            pfad.unlink(missing_ok=True)
            self._beschaeftigt = False
            self.fenster.beschaeftigt = False
            return
        self._ins_chat = False
        _spontan(True)                                   # Grafikspeicher-Regel: das Spiel braucht ihn
        try:
            fut = asyncio.run_coroutine_threadsafe(self._zuschauen(text or L.spiel_text(self._spiel), str(pfad)), self._loop)
        except Exception:
            _spontan(False)
            pfad.unlink(missing_ok=True)
            self._beschaeftigt = self.fenster.beschaeftigt = False
            return

        def fertig(f):
            _spontan(False)
            try:
                antwort, bilder, todo = _ergebnis(f.result())
            except Exception:
                antwort, bilder, todo = "", [], ""
            pfad.unlink(missing_ok=True)
            O.im_gui(lambda: self._impuls_antwort(antwort, bilder, todo))

        fut.add_done_callback(fertig)

    # ------------------------------------------------------------- Randleiste und Auge

    def _randknopf(self, name: str) -> None:
        if name == "auge":
            self._auge_klick()
        elif name == "auge_zu":
            self._auge_schliessen()
        elif name == "bereich":
            self._bereich_aufziehen()
        elif name == "rahmen":
            self._rahmen_an = not self._rahmen_an
            if self._rahmen is not None:
                self._rahmen.kraeftig_bis = 0.0
            self._auge_anzeigen()
            if not self._auge.offen:
                self._auge_sagen("Der Rahmen erscheint, sobald mein Auge offen ist." if self._rahmen_an else
                                 "Der Rahmen bleibt ausgeblendet. Der rote Punkt zeigt weiter, wenn ich hinschaue.")
        elif name == "chat":
            self.panel_umschalten()
        elif name == "foto":
            if self._panel is None:
                self._panel_oeffnen()
            self._screenshot_klick()
        elif name == "malen":
            self._feld_zeigen(aktiv=True)
            if self._feld is not None and self._feld.offen and not self._feld.eingabe.text():
                self._feld.eingabe.setText("Mal mir ")
        elif name == "wache" and self._wache_oeffnen is not None:
            self._wache_oeffnen()

    def _auge_sagen(self, text: str) -> None:
        """Hinweis des Auges: ins offene Chatfenster, sonst als Blase."""
        if self._panel is not None:
            self._panel.hinweis(text)
        else:
            self.blase(text, 7)

    def _auge_knoepfe(self, wartet: bool = False) -> None:
        """Die Knöpfe an der Randleiste und im Chatfenster zeigen denselben Stand."""
        for k in (self.fenster.knoepfe, self._panel.augen if self._panel is not None else None):
            if k:
                k["auge"].an, k["auge"].wartet = self._auge.offen, wartet
                k["rahmen"].an = self._rahmen_an

    def _schreibt_gerade(self) -> bool:
        """Im offenen Chatfenster steht etwas Ungesendetes – dann kein Blick, die Nachricht geht vor."""
        return self._panel is not None and bool(self._panel.eingabe.toPlainText().strip() or self._anhaenge)

    def _auge_klick(self) -> None:
        """Zu → auf (vorderstes Fenster, ganz) → rechte Hälfte → linke Hälfte → wieder ganz."""
        if self._zuschauen is None:
            return
        if self._auge.offen:
            self._auge.weiter()
            self._auge_anzeigen(kraeftig=True)
            return
        self._auge_auf(A.ziel_fenster(self._eigene_fenster()))

    def _auge_auf(self, fenster: dict | None, bereich=None) -> None:
        grund = self._auge.oeffnen(fenster, bereich)
        self._auge_anzeigen(kraeftig=not grund)
        if grund:
            self._auge_sagen("🙈 " + grund)
        else:
            self._zeichen_pruefen()

    def _auge_schliessen(self, grund: str = "") -> None:
        war = self._auge.offen
        self._auge.schliessen()
        self._auswahl_weg()
        self._auge_anzeigen()
        self._zeichen_pruefen()
        if war and grund:
            self._auge_sagen("🙈 " + grund)

    def _bereich_aufziehen(self) -> None:
        if self._zuschauen is None or self._auswahl is not None:
            return
        self._auge_schliessen()
        self._feld_weg()
        self._blase_weg()
        if self._panel is not None:                      # steht sonst im Weg; kommt danach wieder
            self._panel.hide()
        a = self._auswahl = R.Auswahl(R.schirm_bei(self.fenster.geometry().center()))
        a.gewaehlt.connect(self._bereich_gewaehlt)
        a.abgebrochen.connect(self._auswahl_weg)
        a.show()
        a.raise_()
        a.activateWindow()
        a.setFocus()

    def _bereich_gewaehlt(self, r: QRect) -> None:
        self._auswahl_weg()
        a, b = _nativ(r.topLeft()), _nativ(r.bottomRight())
        bereich = (a[0], a[1], b[0] + 1, b[1] + 1)
        mitte = ((bereich[0] + bereich[2]) // 2, (bereich[1] + bereich[3]) // 2)
        self._auge_auf(A.ziel_fenster(self._eigene_fenster(), mitte), bereich)

    def _auswahl_weg(self) -> None:
        if self._auswahl is not None:
            a, self._auswahl = self._auswahl, None
            a.hide()
            a.deleteLater()
            if self._panel is not None:
                self._panel.show()

    def _auge_anzeigen(self, kraeftig: bool = False) -> None:
        """Knöpfe und Rahmen an den Stand des Auges angleichen; `kraeftig`: den Rahmen kurz hell zeigen."""
        self._auge_knoepfe()
        if not self._auge.offen:
            self._auge_takt.stop()
            if self._rahmen is not None:
                self._rahmen.hide()
            return
        if self._rahmen is None:
            self._rahmen = R.Rahmen()
        if kraeftig:                                     # ein neuer Bereich ist immer kurz zu sehen
            self._rahmen.kraeftig_bis = time.time() + 3.5
        self._rahmen_folgen()
        self._auge_takt.start()

    def _rahmen_folgen(self) -> None:
        if self._rahmen is None or not self._auge.offen:
            return
        b = self._auge.bereich()
        zeigen = self._rahmen_an or time.time() < self._rahmen.kraeftig_bis
        if b is None or not zeigen or self._versteckt_fuer_foto or self.fenster.knoepfe["auge"].wartet:
            self._rahmen.hide()
            return
        self._rahmen.farben = self.fenster._ring_farben()
        self._rahmen.zeigen(_logisch_rechteck(b))

    def _zeichen_pruefen(self) -> None:
        """Das rote Zeichen steht, solange das Auge offen ist oder sie beim Spielen zuschaut – ohne Schalter."""
        spiel = self._gezeigt and self._spiel is not None and self._zuschauen is not None and L.zuschauen_an()
        if not (self._auge.offen or spiel) or self._versteckt_fuer_foto:
            if self._zeichen is not None:
                self._zeichen.hide()
            return
        if self._zeichen is None:
            self._zeichen = R.Zeichen()
        b = self._auge.bereich() if self._auge.offen else None
        punkt = _logisch_rechteck(b).center() if b else QGuiApplication.primaryScreen().geometry().center()
        self._zeichen.zeigen(R.schirm_bei(punkt))

    def _zeichen_blitz(self) -> None:
        self._zeichen_pruefen()
        if self._zeichen is not None:
            self._zeichen.blitz()

    def _auge_pruefen(self, s: dict) -> None:
        """In jedem Takt: Darf das Auge offen bleiben? Und ist ein Blick fällig?"""
        a = self._auge
        if not a.offen:
            return
        stand, grund = a.pruefen(self._eigene_fenster())
        if stand == "zu":
            self._auge_schliessen(f"Auge zu: {grund}." if grund else "")
            return
        self._auge_knoepfe(wartet=stand == "warten")
        if (stand != "frei" or time.time() < a.naechster or self._beschaeftigt or self._schreibt_gerade()
                or self._auswahl is not None or s.get("farbe") == "rot" or leerlauf_s() > 90):
            return
        a.geplant()
        self._auge_blick()

    def _bereich_foto(self):
        """Nur den Bereich aufnehmen, ohne Rahmen; eigene Fenster darüber werden grau übermalt."""
        b = self._auge.bereich()
        if b is None:
            return None
        p = A.RAND_PX
        r = _logisch_rechteck((b[0] + p, b[1] + p, b[2] - p, b[3] - p))
        schirm = QGuiApplication.screenAt(r.center())
        if schirm is None:
            return None
        g = schirm.geometry()
        r = r.intersected(g)
        if r.width() < 40 or r.height() < 40:
            return None
        bild = schirm.grabWindow(0, r.x() - g.x(), r.y() - g.y(), r.width(), r.height())
        if bild.isNull():
            return None
        m = QPainter(bild)
        for w in (self.fenster, self._feld, self._blase, self._zeichen, self._panel):
            if w is not None and w.isVisible() and w.geometry().intersects(r):
                m.fillRect(w.geometry().translated(-r.topLeft()), QColor("#50505a"))
        m.end()
        return bild.toImage()

    def _auge_blick(self) -> None:
        """Passwortfeld suchen (Thread) → Foto (GUI) → noch einmal suchen → erst dann an die Sitzung."""
        a = self._auge
        hwnd, runde = a.hwnd, a.runde
        self._beschaeftigt = True

        def suchen():
            fund = A.passwort_im_fenster(hwnd)
            O.im_gui(lambda: self._auge_foto(fund, runde))

        threading.Thread(target=suchen, name="nemi-augenschutz", daemon=True).start()

    def _auge_feld_frei(self, fund: bool | None, runde: int) -> bool:
        """Antwort der Suche nach Passwortfeldern auswerten; nur True erlaubt das Foto."""
        a = self._auge
        if not a.offen or a.runde != runde:
            return False
        if fund:
            self._auge_schliessen("Auge zu: Passwortfeld.")
            return False
        if fund is None:
            a.ungeprueft += 1
            if a.ungeprueft >= A.UNGEPRUEFT_ZU:
                self._auge_schliessen("Auge zu: Ich kann bei diesem Fenster nicht prüfen, ob ein Passwortfeld da ist.")
            else:
                a.naechster = time.time() + A.BLICK_ERSTER_S
            return False
        a.ungeprueft = 0
        return True

    def _auge_foto(self, fund: bool | None, runde: int) -> None:
        a = self._auge
        self._beschaeftigt = False
        if (not self._auge_feld_frei(fund, runde) or self._schreibt_gerade() or self._auswahl is not None
                or a.pruefen(self._eigene_fenster())[0] != "frei"):
            return
        try:
            bild = self._bereich_foto()
        except Exception:
            bild = None
        if bild is None:
            return
        if a.pruefen(self._eigene_fenster())[0] != "frei":   # währenddessen gewechselt: Foto verwerfen
            return
        klein = bild.scaled(32, 18).convertToFormat(bild.Format.Format_Grayscale8)
        probe = b"".join(bytes(klein.constScanLine(y))[:32] for y in range(18))
        if not a.neu(probe):
            return
        self._zeichen_blitz()
        import tempfile
        pfad = Path(tempfile.gettempdir()) / "NemiCLI" / f"auge_{datetime.now():%Y%m%d_%H%M%S}.png"
        text, hwnd = a.text(), a.hwnd
        self._beschaeftigt = True
        self.fenster.beschaeftigt = True

        def vorbereiten():                               # Suchen und Packen dauern: nicht im GUI-Thread
            brauchbar, danach = False, A.passwort_im_fenster(hwnd)
            if danach is False and a.offen and a.runde == runde:
                try:
                    O.foto_speichern(bild, pfad)
                    brauchbar = not L.dunkel(pfad)
                except Exception:
                    brauchbar = False
            O.im_gui(lambda: self._spiel_blick(pfad, self._auge_feld_frei(danach, runde) and brauchbar, text))

        threading.Thread(target=vorbereiten, name="nemi-augenfoto", daemon=True).start()

    # ------------------------------------------------------------- Musik

    def _musik_pruefen(self, s: dict) -> None:
        """Läuft ein Stück aus einem bekannten Musik-Programm länger, ab und zu ein Moment dazu."""
        if not self._musik_an or self._gespuer is None:
            return
        jetzt = time.time()
        if self._gespuer.laeuft_seit(jetzt) < MUSIK_AB_S or jetzt < self._naechster_musik_moment:
            return
        if (self._chat is None or self._beschaeftigt or self._panel is not None or self.fenster.schlaeft
                or s.get("farbe") != "gruen" or not 8 <= datetime.now().hour < 23 or vollbild()):
            return
        from . import klang
        stueck = klang.stueck()
        if stueck is None or stueck == self._letztes_stueck:
            self._naechster_musik_moment = jetzt + 5 * 60
            return
        self._letztes_stueck = stueck
        self._naechster_musik_moment = jetzt + random.uniform(*MUSIK_PAUSE_MIN) * 60
        self._naechster_impuls = max(self._naechster_impuls, self._impuls_zeit())
        self._impuls_starten(musik_text(self.name, *stueck))

    # ------------------------------------------------------------- Screenshot-Hilfe

    def verstecken(self, ja: bool) -> None:
        """Kugel und Fenster kurz weg, damit sie nicht selbst auf dem Foto sind (GUI-Thread)."""
        self._versteckt_fuer_foto = ja
        if ja:
            self.fenster.hide()
            if self._panel is not None:
                self._panel.hide()
            self._blase_weg()
            self._feld_weg()
            for w in (self._rahmen, self._zeichen):
                if w is not None:
                    w.hide()
        else:
            if self._gezeigt:
                self.fenster.show()
            if self._panel is not None:
                self._panel.show()
        QApplication.processEvents()

    # ------------------------------------------------------------- Laufen

    def im_gui(self, fn) -> None:
        O.im_gui(fn)

    def laufen(self) -> None:
        """Blockiert (Qt-Hauptschleife). Im Hauptthread aufrufen."""
        self.app.exec()

    def stop(self) -> None:
        if self._form_takt is not None:
            import kugelform
            kugelform.kugel_weg()
        if self._pegel is not None:
            self._pegel.stop()
        if self._taste is not None:
            self._taste.stop()
        O.im_gui(self.app.quit)
