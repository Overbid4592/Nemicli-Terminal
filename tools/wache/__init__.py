"""
wache – NemiCLIs Systemwache: Sensoren, Regeln, lernende Anomalie-Erkennung.

Die Wache sammelt und bewertet; fällt etwas aus dem Rahmen, wird die aktive Persönlichkeit
geweckt, schaut nach und entscheidet – und darf in Grenzen selbst nachjustieren. Alles, was
sie tut, steht im Protokoll.

Bausteine (alles ohne Administratorrechte, alles lokal im Datenordner):

  ereignisse.py   Ereignis / Alarm / Schwere – das gemeinsame Schema
  speicher.py     SQLite: Ereignisse, Alarme, Prozess-Profile, Inventar, Meta
  sensoren.py     Prozesse (psutil-Diff), Netz (Socket-Diff), Dateien (watchdog)
  inventar.py     Tiefenscan: Prozesse, Dienste, Autostart, Aufgaben, Software, Ports
  regeln.py       R001–R014 – bekannte Muster, zuverlässig
  absolvierung.py R015 – Programme auf Anweisung beobachten, Normalbild lernen
  merkmale.py     Ereignis → Zahlenvektor (zwei Merkmalssätze: Prozesse, Dateien)
  wald.py         eigener Isolation Forest auf numpy – kein scikit-learn
  detektor.py     Modell + Kaltstart + Perzentil-Score + Feedback + Persistenz
  nachbilder.py   kleines Netz (Autoencoder, numpy), läuft im Schatten neben dem Wald
  nachbarn.py     Abstand zu gewohnten Beispielen (numpy), dritte Stimme neben Wald und Nachbildern
  schrittzaehler.py  Zähler und Gewohnheit: zwei zählende Stimmen neben dem Folgen-Netz
  agenten.py      Agent-Wächter: 21 Modelle in sieben Bereichen stimmen ab, Ergebnis als Beleg am Ereignis
  treiberliste.py laufende Treiber gegen bekannte Prüfsummen (LOLDrivers), nur Meldung
  pruefstand.py   findet das Gelernte nachgestellte Auffälligkeiten? Wald gegen Netz nach jedem Training
  motor.py        die Pipeline: sammeln → anreichern → bewerten → Regeln → speichern
                  → alle 200 Ereignisse nachtrainieren → bei Alarm die Persönlichkeit wecken
  wiedererkennung.py  Fingerabdruck je Fall – genau so schon mehrfach harmlos: schließt die Wache selbst
  autoscan.py     Schnell- und Vollscan in Abständen von selbst
  belege.py       sammelt Belege vor dem Weckruf, greift unklare Alarme bei neuen Belegen wieder auf
  pruefergebnis.py  Ergebnis von „Jetzt überprüfen“, bis ein Chat es abholt
  nachweis.py     signierter Nachweis für Bauproben außerhalb der Installation
  justierung.py   was die Persönlichkeit selbst ändern darf (Schwelle, stumme Regeln) – mit Grenzen
  tray.py         Symbol in der Taskleiste (pystray) – Grün ruhig, Rot: die Persönlichkeit hat was gefunden
  selbsttest.py   synthetische Ereignisse + Angriffsmuster, ohne Wartezeit

Die Daten liegen in DATEN/Wache/ (wache.db, modelle/, alarme/); Berichte der
Persönlichkeit in DATEN/Berichte/. Was die Persönlichkeit bei einem Alarm tun soll, steht nicht im
Code, sondern in DATEN/Agenten/wache_alarm.md – der Nutzer kann es ändern.
"""

from __future__ import annotations

from pathlib import Path

try:
    from paths import ROOT as _ROOT
except Exception:                          # Selbsttest ohne Bootstrap
    _ROOT = Path(__file__).resolve().parent.parent.parent

ORDNER = _ROOT / "Wache"
DB_PFAD = ORDNER / "wache.db"
MODELL_ORDNER = ORDNER / "modelle"
BERICHTE = _ROOT / "Berichte"
ANLEITUNG = _ROOT / "Agenten" / "wache_alarm.md"
LOCK = ORDNER / "laeuft.json"              # PID + Start des Hintergrund-Prozesses
STOPP = ORDNER / "stopp"                   # Datei da = Hintergrund-Prozess beendet sich
TRAINING_LOG = ORDNER / "training.log"


def ordner_anlegen() -> None:
    ORDNER.mkdir(parents=True, exist_ok=True)
    MODELL_ORDNER.mkdir(parents=True, exist_ok=True)
    BERICHTE.mkdir(parents=True, exist_ok=True)
