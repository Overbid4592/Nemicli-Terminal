"""Der Hintergrund-Prozess: `main.py --wache`.

Hier laufen Motor (Sensoren, Regeln, Modell), Wecker (Alarme → Persönlichkeit),
Tray (Schild neben der Uhr) und Kugel (Schwebekugel auf dem Desktop) zusammen.

Threads: Qt will den Hauptthread – dort laufen Kugel UND Tray in einer
QApplication (oberflaeche.py). Die
asyncio-Schleife für Gespräche der Persönlichkeit läuft in einem eigenen
Thread, der Motor in seinen Sensor-Threads. Was aus diesen Threads an die
Oberfläche will, geht über `oberflaeche.im_gui`. Beendet wird über das
Tray-Menü, /wache stop (Stopp-Datei) oder Strg+C. Ohne Qt (fehlt PySide6)
läuft die Wache kopflos weiter – ohne Schild und Kugel.

main.py stellt: `wecken(alarme, nachhaken=False) -> str` (Weckruf, Bericht zurück),
`chat(text, bilder) -> (antwort, neue_bilder, todo_text)` (Gespräch über die Kugel),
`chat_neu()` (Kugel-Gespräch leeren),
den Programm-Ordner und den Namen der aktiven Persönlichkeit.
"""

from __future__ import annotations

import asyncio
import sys
import threading
import time
from pathlib import Path

import officelink

from . import BERICHTE, DB_PFAD, ordner_anlegen, zugang
from .justierung import einstellungen
from .motor import Motor, _testlauf
from .ordnerwache import Ordnerwache
from .speicher import UNKLAR_TAGE
from .wecker import Wecker

ERSTSCAN_AB_S = 120                    # … der einmalige Vollscan nach einer Neuinstallation früher
AUTOSCAN_AB_S = 600                    # erst so lange nach dem Start der Wache scannt sie von selbst
NACHPRUEFEN_S = 1800                   # so oft (Sekunden) sucht die Wache neue Belege zu unklaren Alarmen
VORPRUEFER_FRAGEN_S = 3600             # so oft (Sekunden) prüft der Dienst, ob der Vorprüfer lernen kann
VORPRUEFER_GEFRAGT = "vorpruefer_gefragt"


class Dienst:
    def __init__(self, wecken, install_ordner: Path, *, chat=None, chat_neu=None, zuschauen=None,
                 name: str = "Persönlichkeit", nutzer: str = "du", mit_tray: bool = True, mit_kugel: bool = True,
                 name_von=None, office=None):
        ordner_anlegen()
        self.install = install_ordner
        self.name = name
        self.nutzer = nutzer
        self._name_von = name_von
        self.motor = Motor(DB_PFAD)
        zugang.motor = self.motor
        self.loop = asyncio.new_event_loop()
        self.kugel = None
        self.wecker = Wecker(self.motor.speicher, wecken, self.loop,
                             chat_ruhe=lambda: self.kugel.chat_ruhe_s() if self.kugel is not None else float("inf"))
        self.motor.bei_alarm.append(self.wecker.alarm)
        self.motor.bei_alarm.append(self._tray_hinweis)
        self._ordnerwache_an = True
        self.ordnerwache = Ordnerwache(melden=self._melden,
                                       aktiv=lambda: self._ordnerwache_an and not self.pausiert)
        self.pausiert = False
        self.kugel_erlaubt = mit_kugel
        self._kugel_schalter = mit_kugel      # --ohne-kugel gilt, bis der Nutzer sie selbst zeigt
        self._ende = threading.Event()
        self._beendet = threading.Event()     # beenden() ganz durchgelaufen (Motor gespeichert, Lock weg)
        self._schalten = threading.Lock()     # Pausieren und Fortsetzen nacheinander, nie gleichzeitig
        self._einstellungs_stand = ""
        self._stoerung_gemeldet = ""
        self._nachpruefer: threading.Thread | None = None
        self._chat = chat
        self._chat_neu = chat_neu
        self._zuschauen = zuschauen
        self._office = office                 # Coroutine: Nemi Office öffnen (Desktop-Verknüpfung, /office)
        self.tray = None
        self.gui = None
        try:
            from . import oberflaeche
            self.gui = oberflaeche.anwendung()
        except Exception as exc:
            print(f"Oberfläche nicht verfügbar (PySide6?): {exc} – Wache läuft ohne Schild und Kugel.")
        if mit_tray and self.gui is not None:
            from .tray import Tray
            self.tray = Tray(stand=self.stand, aktion=self.aktion, install_ordner=install_ordner, scans=self._scans,
                             pruefung=self._pruefung,
                             berichte=BERICHTE, extra_menue=self._extra_menue, oeffnen=self.nemicli_oeffnen)

    # ------------------------------------------------------------- Zustand

    def stand(self) -> dict:
        # Beim Herunterfahren ist die Datenbank schon zu – das Tray-Menü fragt
        # aber weiter nach dem Stand, solange es offen ist. Dann ohne Datenbank.
        if self._ende.is_set():
            return {"farbe": "grau", "zahl": 0, "text": "🛡 NemiCLI-Wache · beendet",
                    "pausiert": True, "kugel": False}
        try:
            st = self.motor.speicher.alarm_statistik()
        except Exception:
            return {"farbe": "grau", "zahl": 0, "text": "🛡 NemiCLI-Wache · beendet",
                    "pausiert": True, "kugel": False}
        offen, echt = st.get("offen", 0), st.get("echt", 0)
        try:
            unklar = self.motor.speicher.unklar(time.time() - UNKLAR_TAGE * 86400)
        except Exception:
            unklar = 0
        gestoert = self.motor.gestoert or ("" if self.motor.laeuft else "Motor steht")
        # Die Zahl am Symbol zählt echt + offen + unklar – der Text nennt jeden Teil, der dazugehört.
        rest = " · ".join(t for n, t in ((offen, f"{offen} offen"), (unklar, f"{unklar} unklar (wird beobachtet)"))
                          if n)
        if self.pausiert:
            farbe, text = "grau", "🛡 NemiCLI-Wache · pausiert"
        elif echt:
            farbe, text = "rot", f"🛡 NemiCLI-Wache · {echt} ECHTE Auffälligkeit(en)!" + (f" · {rest}" if rest else "")
            if gestoert:
                text += " · Wache gestört"
        elif gestoert:
            farbe, text = "grau", f"🛡 NemiCLI-Wache · GESTÖRT: {gestoert}" + (f" · {rest}" if rest else "")
        elif offen:
            farbe, text = "gelb", f"🛡 NemiCLI-Wache · {offen} offene Alarme" + (
                f" · {unklar} unklar (wird beobachtet)" if unklar else "")
        elif unklar:
            farbe, text = "gelb", f"🛡 NemiCLI-Wache · {unklar} unklare(r) Alarm(e) – wird beobachtet"
        else:
            m = self.motor.stand()
            dl = m.get("dl") or {}
            folgen = ("" if not dl.get("an") else
                      " · Folgen-Netz " + ("lernt noch" if not dl.get("trainiert") else
                                           "warnt" if dl.get("alarm") else "im Schatten"))
            text = (f"🛡 NemiCLI-Wache · ruhig · {m['gespeichert']} Ereignisse · "
                    f"Modell {'trainiert' if m['ml']['trainiert'] else 'lernt noch'}{folgen}")
            farbe = "gruen"
        return {"farbe": farbe, "zahl": offen + echt + unklar, "text": text, "pausiert": self.pausiert,
                "kugel": self.kugel_erlaubt}

    def _melden(self, titel: str, text: str) -> None:
        """Hinweis neben der Uhr – wenn die Kugel gerade nicht zu sehen ist."""
        if self.tray is not None:
            self.tray.melden(titel, text)

    def _aufgabe_fertig(self, e: dict) -> None:
        """Hintergrund-Aufgabe im Wache-Prozess fertig (Thread der asyncio-Schleife)."""
        if self.kugel is not None:
            self.kugel.im_gui(lambda: self.kugel.aufgabe_fertig(e))
        else:
            self._melden("NemiCLI", f"{'Fertig' if e.get('ok') else 'Gescheitert'}: {e.get('titel', '')}")

    def _erinnerungen_ohne_kugel(self) -> None:
        """Ohne Kugel (kein Qt, kein Chat) holt der Wächter fällige Erinnerungen ab."""
        if self.kugel is not None:
            return
        from . import erinnerungen
        if erinnerungen.terminal_offen():            # ein offenes NemiCLI-Fenster holt sie selbst ab
            return
        for d in erinnerungen.abholen():
            self._melden("Erinnerung", erinnerungen.meldung(d))

    def _tray_hinweis(self, alarme) -> None:
        if self.tray is None:
            return
        hohe = [a for a in alarme if int(a.schwere) >= 3]
        if hohe:
            a = hohe[0]
            mehr = f" (+{len(hohe) - 1} weitere)" if len(hohe) > 1 else ""
            self.tray.melden(f"Wache: {a.schwere.label}", f"{a.titel}{mehr}")
        self.tray.aktualisieren()

    def kugel_sichtbar(self) -> bool:
        """Kugel nur, wenn erlaubt, nicht pausiert und kein NemiCLI-Terminal offen ist – oder wenn das Terminal
        selbst zur Kugel geworden ist (kugelform). Hat der Nutzer sie an den Rand geheftet, bleibt sie dort auch
        neben dem Terminal."""
        if not self.kugel_erlaubt or self._ende.is_set():
            return False
        try:
            import kontextmenue
            if kontextmenue.nemicli_laeuft():
                import kugelform
                if kugelform.ist_kugel():
                    return True
                if (k := getattr(self, "kugel", None)) is not None and k.fenster.rand:
                    return True
                from . import lebendig
                return lebendig.zuschauen_an() and lebendig.spiel_im_vordergrund() is not None   # Spiel-Begleiterin
        except Exception:
            pass
        return True

    # ------------------------------------------------------------- Aktionen

    @staticmethod
    def _scans() -> dict:
        """Laufende Scans und ob ein angefangener Vollscan wartet – für Symbol und Menü."""
        from . import autoscan
        return {"laufend": autoscan.laufende(), "voll_wartet": autoscan.voll_angehalten()}

    def _pruefung(self) -> dict:
        """Für den Menüpunkt „Jetzt überprüfen“: wie viele Alarme warten und ob die Prüfung schon läuft."""
        st = self.motor.speicher.alarm_statistik()
        return {"zahl": st.get("offen", 0) + self.motor.speicher.unklar(time.time() - UNKLAR_TAGE * 86400),
                "laeuft": self.wecker.wunsch_laeuft()}

    def _scan_aktion(self, name: str) -> None:
        """scan_start:voll · scan_pause:schnell · scan_weiter:… · scan_stopp:… – im eigenen Faden, der Start wartet."""
        was, _, art = name.partition(":")

        def _los():
            from . import scanlauf
            if art not in scanlauf.ARTEN:
                return
            try:
                text = (scanlauf.starten(art) if was == "scan_start" else
                        scanlauf.anhalten(art) if was == "scan_stopp" else
                        scanlauf.pausieren(art, was == "scan_pause"))
            except Exception as exc:
                text = f"{type(exc).__name__}: {exc}"
            self._melden("Wache-Scan", text)
            if self.tray is not None:
                self.tray.aktualisieren()
        threading.Thread(target=_los, daemon=True, name="wache-scan").start()

    def _autoscan(self) -> None:
        try:
            from . import autoscan
            erster = autoscan.erster_offen()
            art = autoscan.pruefen()
            if art == "voll" and erster:
                self._melden("Ich lerne jetzt deinen PC kennen",
                             "Einmaliger Vollscan nach der Installation, im Hintergrund. Pausieren und anhalten: "
                             "Rechtsklick auf das Schild.")
            if art and self.tray is not None:
                self.tray.aktualisieren()
        except Exception as exc:
            try:
                import debugbericht
                debugbericht.ereignis(f"Wache: Scan von selbst gescheitert ({type(exc).__name__}: {exc})")
            except Exception:
                pass

    def _extra_menue(self) -> list[tuple]:
        return [
            (lambda: "Kugel verstecken" if self.kugel_erlaubt else "Kugel zeigen", lambda: self.aktion("kugel")),
            (lambda: f"Mit {self.kugel.name if self.kugel is not None else self.name} reden (Kugel-Fenster)",
             lambda: self.aktion("chat")),
            (self._guthaben_text, lambda: None),
        ]

    @staticmethod
    def _guthaben_text() -> str:
        try:
            import guthaben
            return f"🎁 Guthaben: {guthaben.stand_text()}"
        except Exception:
            return "🎁 Guthaben: unbekannt"

    def aktion(self, name: str) -> None:
        if name == "pruefen":                    # still: das Ergebnis erzählt die KI im nächsten offenen Chat
            threading.Thread(target=self.wecker.jetzt_pruefen, daemon=True, name="wache-jetzt-pruefen").start()
        elif name.startswith("scan_"):
            self._scan_aktion(name)
        elif name == "inventar":
            self.motor.inventar_starten()
        elif name == "training":
            threading.Thread(target=self.motor.trainieren, args=("Nutzer",), daemon=True).start()
        elif name == "pause":
            # start() und stop() warten auf laufende Durchläufe (Training, Sensoren): nicht im Menü-Thread.
            if self.pausiert:
                def _fortsetzen():
                    with self._schalten:
                        if not self.pausiert and not self._ende.is_set():
                            self.motor.start()
                self.pausiert = False
                threading.Thread(target=_fortsetzen, daemon=True, name="wache-fortsetzen").start()
            else:
                def _anhalten():
                    with self._schalten:
                        if self.pausiert:
                            self.motor.stop()
                self.pausiert = True
                threading.Thread(target=_anhalten, daemon=True, name="wache-pausieren").start()
            if self.tray:
                self.tray.aktualisieren()
        elif name == "kugel":
            self.kugel_erlaubt = not self.kugel_erlaubt
            self._kugel_schalter = True
            try:
                from .justierung import speichern
                speichern({"kugel": self.kugel_erlaubt})
            except Exception:
                pass
            if self.kugel_erlaubt:               # „Kugel zeigen“ holt sie auch zurück, wenn sie sich versteckt hat
                try:
                    from . import steuerung
                    z = steuerung.lesen()
                    if z.get("versteckt"):
                        z["versteckt"] = False
                        steuerung.schreiben(z)
                except Exception:
                    pass
        elif name == "wache_fenster":
            def _wunsch():
                try:
                    import kontextmenue
                    kontextmenue.wache_fenster_wuenschen()
                except Exception:
                    pass
            threading.Thread(target=_wunsch, daemon=True, name="wache-fenster").start()   # startet ggf. NemiCLI
        elif name == "chat":
            if self.kugel is not None:
                self.kugel_erlaubt = self._kugel_schalter = True
                self.kugel.im_gui(self.kugel.panel_umschalten)
        elif name == "beenden":
            self.beenden()

    def nemicli_oeffnen(self) -> None:
        try:
            import kugelform
            if kugelform.ist_kugel() and (f := kugelform.fenster()) is not None:
                kugelform.holen(int(f["pid"]))      # läuft schon, nur als Kugel: kein zweites starten
                return
            import kontextmenue
            kontextmenue.fenster_starten()
        except Exception:
            pass

    def screenshot(self) -> Path | None:
        """Bildschirmfoto für die Kugel – wird aus dem GUI-Thread aufgerufen (Knopf im Fenster)."""
        from datetime import datetime
        from . import _ROOT, oberflaeche
        pfad = _ROOT / "Bilder" / "Screenshots" / f"screen_{datetime.now():%Y%m%d_%H%M%S}.png"
        # Kugel und Fenster kurz weg, damit sie nicht selbst drauf sind
        if self.kugel is not None:
            self.kugel.verstecken(True)
            time.sleep(0.35)
        try:
            return oberflaeche.bildschirmfoto(pfad)
        finally:
            if self.kugel is not None:
                self.kugel.verstecken(False)

    BEENDEN_WARTEN_S = 60.0

    def beenden(self) -> None:
        if self._ende.is_set():
            # Zweiter Aufruf (etwa laufen() nach dem Ende der Oberfläche): erst zurück, wenn der erste
            # fertig ist – sonst endet der Prozess mitten im Speichern des Motors.
            self._beendet.wait(self.BEENDEN_WARTEN_S)
            return
        self._ende.set()
        try:
            self._beenden_schritte()
        finally:
            self._beendet.set()

    def _beenden_schritte(self) -> None:
        # Erst das Schild weg, dann die Datenbank zu – andersherum griff das
        # Tray-Menü noch auf die geschlossene Datenbank zu.
        if self.tray:
            self.tray.stop()
        if self.gui is not None:
            from . import oberflaeche
            oberflaeche.beenden()
        try:                                     # ohne Wache weckt niemand einen wegen eines Bildes angehaltenen Scan
            from . import autoscan
            autoscan.mal_pause(False)
        except Exception:
            pass
        try:
            self.ordnerwache.beenden()
        except Exception:
            pass
        try:
            with self._schalten:                 # ein laufendes Pausieren erst zu Ende
                self.motor.beenden()
        except Exception:
            pass
        # Ein laufendes Bild abbrechen: der Prozess wartete sonst bis zu dessen Ende, die Sperre wäre aber schon
        # weg – ein neues NemiCLI startete eine zweite Wache neben dieser.
        try:
            import malkind
            malkind.schluss()
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        zugang.lock_loeschen()

    # ------------------------------------------------------------- Laufen

    def _waechter(self) -> None:
        """Stopp-Datei jede Sekunde, Einstellungen und Lebenszeichen alle 10 s.
        Jeder Schritt ist einzeln abgesichert: ein Fehler (Datei kurz gesperrt) darf
        den Wächter nicht beenden, sonst wirkt /wache stop nicht mehr."""
        from . import autoscan
        takt = 0
        while not self._ende.wait(1):
            try:
                if zugang.stopp_gewuenscht():
                    try:
                        zugang.STOPP.unlink(missing_ok=True)
                    except OSError:
                        pass
                    # Das Beenden geschieht nie still: es steht im Aktions-Protokoll, NemiCLI zeigt es beim nächsten Start.
                    try:
                        import protokoll
                        protokoll.schreibe("wache_stopp", "Wache über die Stopp-Datei beendet", "ok",
                                           veraendernd=True, wer="Wache")
                    except Exception:
                        pass
                    self.beenden()
                    return
            except Exception:
                pass
            try:
                if self._office is not None and officelink.abholen(officelink.WUNSCH_WACHE):
                    asyncio.run_coroutine_threadsafe(self._office(), self.loop)
            except Exception:
                pass
            takt += 1
            if takt % 10:
                continue
            for schritt in (self._einstellungen_pruefen, zugang.lock_schreiben, self._stoerung_pruefen,
                            self.motor.folgen.zeiger_pruefen, self._erinnerungen_ohne_kugel):
                try:
                    schritt()
                except Exception:
                    pass
            if not self.pausiert:
                try:
                    self.wecker.pruefen()        # Zähl-Trigger, auch für Liegengebliebenes nach dem Start
                except Exception:
                    pass
            try:
                autoscan.mal_pause()
            except Exception:
                pass
            if takt % 60 == 0 and not self.pausiert and not _testlauf() and (
                    takt >= AUTOSCAN_AB_S or takt >= ERSTSCAN_AB_S and autoscan.erster_offen()):
                threading.Thread(target=self._autoscan, daemon=True, name="wache-autoscan").start()
            if takt % NACHPRUEFEN_S == 300 and not self.pausiert and not self._nachpruefer_laeuft():
                # Prüfsummen dauern: eigener Faden, damit Stopp-Datei und Lebenszeichen weiterlaufen.
                self._nachpruefer = threading.Thread(target=self._nachpruefen, daemon=True, name="wache-nachpruefen")
                self._nachpruefer.start()
            if takt % VORPRUEFER_FRAGEN_S == 60:
                try:
                    self._vorpruefer_fragen()
                except Exception:
                    pass

    def _nachpruefer_laeuft(self) -> bool:
        return self._nachpruefer is not None and self._nachpruefer.is_alive()

    def _nachpruefen(self) -> None:
        try:
            self.wecker.nachpruefen()
        except Exception as exc:
            try:
                import debugbericht
                debugbericht.ereignis(f"Wache: Nachprüfen gescheitert ({type(exc).__name__}: {exc})")
            except Exception:
                pass

    def _vorpruefer_fragen(self) -> None:
        """Reichen die Urteile zum Lernen und ist der Vorprüfer noch nicht gelernt: einmal neben der Uhr melden."""
        sp = self.motor.speicher
        if self.tray is None or sp.meta(VORPRUEFER_GEFRAGT):
            return
        from . import vorpruefer as VP, vorpruefer_lernen as VPL
        if VP.lora_datei() is not None or VPL.laeuft() is not None or sp.lern_urteile_zahl() < VPL.MIN_ECHT:
            return
        sp.meta_setzen(VORPRUEFER_GEFRAGT, str(int(time.time())))
        self.tray.melden("Wache: Vorprüfer kann lernen",
                         "Genug Urteile gesammelt – im Wache-Fenster unter 🧠 mit einem Knopf einrichten. "
                         "Er nimmt dir dann einfache Fehlalarme ab.")

    def _stoerung_pruefen(self) -> None:
        """Wechsel nach „gestört“ einmal als Hinweis neben der Uhr melden."""
        if self.pausiert:
            return
        jetzt = self.motor.gestoert or ("" if self.motor.laeuft else "Motor steht")
        if jetzt and not self._stoerung_gemeldet and self.tray is not None:
            self.tray.melden("Wache gestört", jetzt)
            self.tray.aktualisieren()
        elif not jetzt and self._stoerung_gemeldet and self.tray is not None:
            self.tray.aktualisieren()
        self._stoerung_gemeldet = jetzt

    def _einstellungen_pruefen(self) -> None:
        try:
            e = einstellungen()
            stand = repr(sorted((k, repr(v)) for k, v in e.items()))
            if stand != self._einstellungs_stand:
                self._einstellungs_stand = stand
                self.motor.einstellungen_uebernehmen()
                self.kugel_erlaubt = bool(e.get("kugel", True)) and self._kugel_schalter
                self._ordnerwache_an = bool(e.get("ordnerwache", True))
        except Exception:
            pass

    def _asyncio_thread(self) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_forever()
        finally:
            self.loop.close()

    def laufen(self) -> int:
        if not zugang.lock_beanspruchen():       # gleichzeitig gestartete zweite Wache
            print("Die Wache läuft schon.")
            return 0
        try:
            import hintergrund
            hintergrund.BEI_FERTIG.append(self._aufgabe_fertig)
        except Exception:
            pass
        try:
            import autobackup                    # tägliche Sicherung, auch wenn NemiCLI selbst nicht läuft
            autobackup.starten()
        except Exception:
            pass
        self.kugel_erlaubt = bool(einstellungen().get("kugel", True)) and self.kugel_erlaubt
        sys.setswitchinterval(0.001)             # Sensoren geben früher ab: die Kugel zeichnet im selben Prozess
        threading.Thread(target=self._asyncio_thread, daemon=True, name="wache-asyncio").start()
        self.motor.start()
        self._ordnerwache_an = bool(einstellungen().get("ordnerwache", True))
        self.ordnerwache.starten()
        threading.Thread(target=self._waechter, daemon=True, name="wache-waechter").start()
        try:
            if self.tray is not None:
                self.tray.starten()
            if self._chat is not None and self.gui is not None:
                try:
                    from .kugel import Kugel
                    self.kugel = Kugel(stand=self.stand, chat=self._chat, schleife=self.loop,
                                       sichtbar=self.kugel_sichtbar, name=self.name, nutzer=self.nutzer,
                                       nemicli_oeffnen=self.nemicli_oeffnen, screenshot=self.screenshot,
                                       chat_neu=self._chat_neu, name_von=self._name_von,
                                       erinnerungen=True, leben=True, musik=True, melden=self._melden,
                                       zuschauen=self._zuschauen, frage_taste=True, form=True,
                                       wache_oeffnen=lambda: self.aktion("wache_fenster"))
                except Exception as exc:
                    print(f"Kugel nicht verfügbar: {exc}")
                    self.kugel = None
            if self.gui is not None:
                self.gui.exec()              # blockiert bis beenden()
            else:
                while not self._ende.wait(1):
                    pass
        except KeyboardInterrupt:
            pass
        finally:
            self.beenden()
        return 0
