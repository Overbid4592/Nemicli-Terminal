"""
ersteinrichtung.py - Das Fenster von installer.bat: richtet NemiCLI aus dem Quelltext ein.

Läuft mit dem Python des Systems, bevor es ein venv gibt: nur Standardbibliothek. Ohne tkinter
(oder mit --text) geht dieselbe Einrichtung als Text im Konsolenfenster.

Rückgabe an installer.bat: 0 = NemiCLI starten, 2 = geschlossen, ohne zu starten, 1 = Fehler.
"""
from __future__ import annotations

import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
MINDEST_PYTHON = (3, 14)
PLATZ_MB = 1500                      # venv rund 1 GB, dazu die Downloads
PROBE = "import httpx, rich, prompt_toolkit, dotenv, textual"
STARTEN, GESCHLOSSEN, FEHLER = 0, 2, 1
SCHRITTE = ("Python prüfen", "Eigenen Bereich anlegen", "Bausteine holen", "Alles zusammensetzen")

HILFE = (
    (r"getaddrinfo|NewConnectionError|ConnectionError|Max retries|timed out|ReadTimeout|ProxyError|SSLError",
     "Ich komme gerade nicht ins Internet.", "Prüfe kurz deine Verbindung und versuch es dann noch einmal."),
    (r"No space left|Errno 28|WinError 112",
     "Auf der Festplatte ist kein Platz mehr.", "Schaffe etwas Platz und versuch es dann noch einmal."),
    (r"WinError (5|32)\b|Permission ?denied|PermissionError|Zugriff verweigert",
     "Ich darf in diesem Ordner gerade nichts ändern.",
     "Schließe NemiCLI, falls es noch läuft. Hilft das nicht, verschiebe den Ordner an einen anderen Platz."),
    (r"No matching distribution|Could not find a version|requires a different Python",
     "Ein Baustein passt nicht zu deinem Python.", "Am besten klappt es mit Python 3.14 von python.org."),
)


class Angehalten(Exception):
    pass


class Panne(Exception):
    """Fehler mit einem Satz, was los ist, und einem, was hilft."""

    def __init__(self, was: str, rat: str):
        super().__init__(was)
        self.was, self.rat = was, rat


def panne_aus(ausgabe: str) -> Panne:
    for muster, was, rat in HILFE:
        if re.search(muster, ausgabe, re.I):
            return Panne(was, rat)
    return Panne("Das hat leider nicht geklappt.", "Versuch es noch einmal. Unter „Details“ steht, was genau passiert ist.")


def _name(text: str) -> str:
    return re.sub(r"[-_.]+", "-", text).lower()


class PipStand:
    """Liest die Ausgabe von pip mit: welcher Schritt, wie weit (0–1), welcher Baustein."""

    def __init__(self):
        self.gesucht: set[str] = set()
        self.geholt: set[str] = set()
        self.einbauen: list[str] = []
        self.anteil = 0.0
        self.text = "Ich schaue nach, was gebraucht wird …"

    def zeile(self, z: str) -> None:
        s = z.strip()
        if m := re.match(r"Collecting ([A-Za-z0-9._-]+)", s):
            self.gesucht.add(_name(m[1]))
            self.text = f"Ich schaue nach, was gebraucht wird … {len(self.gesucht)} Bausteine"
            self._setzen(0.35 * (1 - math.exp(-len(self.gesucht) / 30)))
        elif m := re.match(r"(?:Downloading|Using cached) ([A-Za-z0-9._]+?)-\d\S*\.(?:whl|tar\.gz|zip)(?!\S)", s):
            self.geholt.add(_name(m[1]))
            alle = max(len(self.gesucht), len(self.geholt))
            self.text = f"Baustein {len(self.geholt)} von {alle}: {m[1]}"
            self._setzen(0.35 + 0.65 * len(self.geholt) / alle)
        elif s.startswith("Installing collected packages:"):
            self.einbauen = [_name(x.strip()) for x in s.split(":", 1)[1].split(",") if x.strip()]
            self._setzen(1.0)

    def _setzen(self, wert: float) -> None:
        self.anteil = max(self.anteil, min(1.0, wert))       # ein Balken läuft nie rückwärts


class Einrichtung:
    """Der Ablauf ohne Oberfläche. `melden(schritt, anteil, text)` und `protokoll(zeile)` kommen aus dem Arbeitsfaden."""

    def __init__(self, wurzel: Path = WURZEL, melden=lambda *a: None, protokoll=lambda z: None):
        self.wurzel, self.melden, self.protokoll = wurzel, melden, protokoll
        self.venv_py = wurzel / "venv" / "Scripts" / "python.exe"
        self._halt = threading.Event()
        self._prozess: subprocess.Popen | None = None

    def anhalten(self) -> None:
        self._halt.set()
        if (p := self._prozess) and p.poll() is None:
            p.terminate()

    def _pruefen(self) -> None:
        if self._halt.is_set():
            raise Angehalten

    def _lauf(self, befehl: list, je_zeile=None) -> tuple[int, str]:
        self._pruefen()
        umgebung = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        zeilen: list[str] = []
        with subprocess.Popen([str(b) for b in befehl], cwd=self.wurzel, env=umgebung, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as p:
            self._prozess = p
            if self._halt.is_set():                          # zwischen Prüfung und Start angehalten
                p.terminate()
            for z in p.stdout:
                zeilen.append(z)
                self.protokoll(z.rstrip())
                if je_zeile:
                    je_zeile(z)
        self._prozess = None
        self._pruefen()
        return p.returncode, "".join(zeilen)

    def vollstaendig(self) -> bool:
        return self.venv_py.exists() and self._lauf([self.venv_py, "-c", PROBE])[0] == 0

    def ausfuehren(self) -> None:
        self.melden(0, 0.0, "Ich schaue, ob Python passt …")
        if sys.version_info[:2] < MINDEST_PYTHON:
            raise Panne(f"Dein Python ist zu alt ({sys.version_info[0]}.{sys.version_info[1]}).",
                        "Hol dir Python 3.14 von python.org und starte mich danach noch einmal.")
        if not self.venv_py.exists() and shutil.disk_usage(self.wurzel).free < PLATZ_MB * 2 ** 20:
            raise panne_aus("No space left")
        self.melden(1, 0.0, "Ich lege einen eigenen Bereich an, damit nichts durcheinanderkommt …")
        if not self.venv_py.exists() or self._lauf([self.venv_py, "-c", "import pip"])[0] != 0:
            code, aus = self._lauf([sys.executable, "-m", "venv", self.wurzel / "venv"])
            if code or not self.venv_py.exists():
                raise panne_aus(aus)
        pip = [self.venv_py, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
               "--progress-bar", "off"]
        self._lauf([*pip, "--upgrade", "pip"])               # scheitert es, geht es mit dem mitgelieferten pip weiter
        stand = PipStand()
        self.melden(2, 0.0, stand.text)

        def zeile(z: str) -> None:
            stand.zeile(z)
            if stand.einbauen:
                if not zaehler.is_alive():
                    zaehler.start()
            else:
                self.melden(2, stand.anteil, stand.text)

        ende = threading.Event()
        zaehler = threading.Thread(target=self._einbau_zaehlen, args=(stand, ende), daemon=True)
        try:
            code, aus = self._lauf([*pip, "-r", self.wurzel / "requirements.txt"], zeile)
        finally:
            ende.set()
            if zaehler.is_alive():
                zaehler.join()
        if code:
            raise panne_aus(aus)
        self.melden(3, 0.99, "Ich probiere kurz, ob alles zusammenpasst …")
        if not self.vollstaendig():
            raise Panne("Ein paar Bausteine fehlen noch.", "Versuch es noch einmal, dann hole ich sie nach.")
        self.melden(4, 1.0, "")

    def _einbau_zaehlen(self, stand: PipStand, ende: threading.Event) -> None:
        """pip schweigt beim Einbauen: der Fortschritt kommt aus den fertigen Paketordnern."""
        ordner = self.wurzel / "venv" / "Lib" / "site-packages"
        soll = set(stand.einbauen)
        while not ende.is_set():
            da = {_name(p.name.removesuffix(".dist-info").rsplit("-", 1)[0]) for p in ordner.glob("*.dist-info")}
            fertig = len(soll & da)
            self.melden(3, 0.98 * fertig / max(1, len(soll)), f"Ich setze alles zusammen … {fertig} von {len(soll)}")
            ende.wait(0.4)


def gesamt(schritt: int, anteil: float) -> float:
    """Anteil am Ganzen: das Holen dauert am längsten."""
    grenzen = (0.0, 0.02, 0.10, 0.65, 1.0)
    if schritt >= 4:
        return 1.0
    return grenzen[schritt] + (grenzen[schritt + 1] - grenzen[schritt]) * anteil


# ---------------------------------------------------------------------------- Text im Konsolenfenster
def als_text(wurzel: Path = WURZEL) -> int:
    letzter = [-1]

    def melden(schritt, anteil, text):
        if schritt != letzter[0]:
            letzter[0] = schritt
            if text:
                print(f"\n  {text}")
        elif text:
            print(f"\r  {gesamt(schritt, anteil):4.0%}  {text[:60]:<60}", end="", flush=True)

    print("\n  Willkommen bei NemiCLI! Schön, dass du da bist.\n  Ich richte jetzt alles für dich ein.")
    zeilen: list[str] = []
    try:
        Einrichtung(wurzel, melden, zeilen.append).ausfuehren()
    except Panne as p:
        print(f"\n\n  {p.was}\n  {p.rat}\n\n  Die letzten Meldungen:")
        print("\n".join("    " + z for z in zeilen[-12:]))
        return FEHLER
    except KeyboardInterrupt:
        print("\n\n  Angehalten. Starte installer.bat einfach wieder, dann geht es weiter.")
        return GESCHLOSSEN
    print("\n\n  Alles bereit! Tippe gleich /einrichten, dann geht es los.\n")
    return STARTEN


# -------------------------------------------------------------------------------------------- Fenster
GRUND, FLAECHE, RAND = "#12101c", "#1b1829", "#332d4a"
TEXT, LEISE = "#f3f0fb", "#a9a2c0"
LILA, ROSA, GRUEN, WARM = "#a78bfa", "#f0abfc", "#6ee7b7", "#fcd34d"


def mischen(a: str, b: str, t: float) -> str:
    x, y = ([int(f[i:i + 2], 16) for i in (1, 3, 5)] for f in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def _dpi_an() -> None:
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


class Fenster:
    B, H, H_DETAILS = 600, 640, 210

    def __init__(self, tk, wurzel: Path = WURZEL):
        self.tk, self.wurzel = tk, wurzel
        self.ergebnis = GESCHLOSSEN
        self.post: queue.Queue = queue.Queue()
        self.protokoll: list[str] = []
        self.einrichtung: Einrichtung | None = None
        self.schritt, self.ziel_anteil, self.anteil = -1, 0.0, 0.0
        self.zustand = "willkommen"
        self.details_auf = False
        f = self.f = tk.Tk()
        f.withdraw()
        self.m = f.winfo_fpixels("1i") / 96
        f.title("NemiCLI – Installations-Assistent")
        f.configure(bg=GRUND)
        f.resizable(False, False)
        if (icon := WURZEL / "nemicli.ico").exists():
            f.iconbitmap(str(icon))
        self.c = tk.Canvas(f, width=self.px(self.B), height=self.px(self.H), bg=GRUND, highlightthickness=0)
        self.c.pack()
        self.kasten = tk.Text(f, height=1, bg=FLAECHE, fg=LEISE, relief="flat", wrap="word", font=("Consolas", 9),
                              padx=self.px(12), pady=self.px(8), highlightthickness=0, state="disabled")
        self._kugel_bauen()
        self._mitte_setzen()
        self._dunkler_rahmen()
        self.willkommen()
        f.protocol("WM_DELETE_WINDOW", self.schliessen)
        f.bind("<Escape>", lambda e: self.schliessen() if self.zustand != "arbeit" else self.anhalten())
        f.bind("<Return>", lambda e: self.haupt and self.haupt())
        f.deiconify()
        f.lift()
        self._takt()

    def px(self, n: float) -> int:
        return round(n * self.m)

    def _mitte_setzen(self) -> None:
        b, h = self.px(self.B), self.px(self.H)
        x = (self.f.winfo_screenwidth() - b) // 2
        y = max(0, (self.f.winfo_screenheight() - h - self.px(self.H_DETAILS)) // 2)
        self.f.geometry(f"{b}x{h}+{x}+{y}")

    def _dunkler_rahmen(self) -> None:
        try:
            import ctypes
            self.f.update_idletasks()
            griff = ctypes.windll.user32.GetParent(self.f.winfo_id())
            an = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(griff), 20, ctypes.byref(an), 4)
        except (AttributeError, OSError):
            pass

    # ---- Bausteine der Oberfläche
    def _kugel_bauen(self) -> None:
        self.schein = [self.c.create_oval(0, 0, 0, 0, width=0) for _ in range(12)]
        self.koerper = [self.c.create_oval(0, 0, 0, 0, width=0) for _ in range(22)]
        self.funken = [self.c.create_oval(0, 0, 0, 0, width=0) for _ in range(7)]

    def _kugel_malen(self, t: float) -> None:
        kern, rand = {"fertig": (GRUEN, "#0f766e"), "panne": (WARM, "#b45309")}.get(self.zustand, (ROSA, "#6d28d9"))
        atem = math.sin(t * (2.4 if self.zustand == "arbeit" else 1.4))
        x, y, r = self.px(self.B / 2), self.px(112), self.px(46 + 1.6 * atem)
        for i, o in enumerate(self.schein):                  # von außen nach innen heller
            a = i / len(self.schein)
            rr = r + self.px(34 + 5 * atem) * (1 - a)
            self.c.coords(o, x - rr, y - rr, x + rr, y + rr)
            self.c.itemconfig(o, fill=mischen(GRUND, rand, 0.42 * a * a))
        for i, o in enumerate(self.koerper):
            a = i / (len(self.koerper) - 1)
            rr, versatz = r * (1 - 0.93 * a), r * 0.34 * a
            self.c.coords(o, x - versatz - rr, y - versatz - rr, x - versatz + rr, y - versatz + rr)
            self.c.itemconfig(o, fill=mischen(rand, kern, a) if a < 0.8 else mischen(kern, "#ffffff", (a - 0.8) * 3.4))
        for i, o in enumerate(self.funken):
            if self.zustand not in ("arbeit", "fertig"):
                self.c.itemconfig(o, state="hidden")
                continue
            w = t * 0.9 + i * math.tau / len(self.funken)
            fx, fy = x + math.cos(w) * r * 1.75, y + math.sin(w) * r * 0.62 + math.sin(w * 2 + i) * self.px(5)
            g = self.px(1.4 + 1.1 * (1 + math.sin(t * 3 + i * 2)))
            self.c.coords(o, fx - g, fy - g, fx + g, fy + g)
            self.c.itemconfig(o, state="normal", fill=mischen(GRUND, kern, 0.45 + 0.5 * (1 + math.sin(w)) / 2))

    def _rund(self, x1, y1, x2, y2, r, **kw):
        x1, y1, x2, y2, r = (self.px(v) for v in (x1, y1, x2, y2, r))
        p = (x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2,
             x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1)
        return self.c.create_polygon(p, smooth=True, **kw)

    def _text(self, x, y, text, groesse=11, farbe=TEXT, fett=False, anker="center", breite=500, **kw):
        return self.c.create_text(self.px(x), self.px(y), text=text, fill=farbe, anchor=anker, width=self.px(breite),
                                  justify="center" if anker in ("center", "n") else "left",
                                  font=("Segoe UI Semibold" if fett else "Segoe UI", groesse), tags="seite", **kw)

    def _knopf(self, x, y, breite, text, tat, haupt=False):
        marke = f"knopf{len(self.c.find_all())}"
        farbe, hell = ("#7c3aed", "#8f56f5") if haupt else (FLAECHE, "#292440")
        form = self._rund(x - breite / 2, y - 21, x + breite / 2, y + 21, 14, fill=farbe,
                          outline="" if haupt else RAND, tags=("seite", marke))
        schrift = self._text(x, y, text, 11, "#ffffff" if haupt else LEISE, fett=haupt)
        self.c.addtag_withtag(marke, schrift)
        self.c.tag_bind(marke, "<Enter>", lambda e: (self.c.itemconfig(form, fill=hell), self.c.config(cursor="hand2")))
        self.c.tag_bind(marke, "<Leave>", lambda e: (self.c.itemconfig(form, fill=farbe), self.c.config(cursor="")))
        self.c.tag_bind(marke, "<ButtonRelease-1>", lambda e: tat())
        if haupt:
            self.haupt = tat
        return schrift

    def _seite(self, zustand: str, titel: str, unter: str) -> None:
        self.zustand = zustand
        self.haupt = None
        self.c.delete("seite")
        self.c.config(cursor="")
        self._text(300, 216, titel, 21, fett=True)
        self._text(300, 246, unter, 11, LEISE, anker="n")

    # ---- Seiten
    def willkommen(self) -> None:
        self._seite("willkommen", "Willkommen bei NemiCLI", "Schön, dass du da bist! Ich richte alles für dich ein.")
        self._rund(60, 300, 540, 492, 18, fill=FLAECHE, outline=RAND, tags="seite")
        for i, (kopf, text) in enumerate((
                ("Ganz von selbst", "Du musst nichts weiter tun, nur kurz warten."),
                ("Schön ordentlich", "Alles bleibt in diesem Ordner, ohne Adminrechte."),
                ("Aus dem Internet", "Rund 250 MB holen, 1 GB Platz. Das dauert ein paar Minuten."))):
            y = 332 + i * 57
            self.c.create_oval(*(self.px(v) for v in (86, y - 5, 96, y + 5)), fill=LILA, width=0, tags="seite")
            self._text(114, y - 11, kopf, 11, fett=True, anker="w", breite=400)
            self._text(114, y + 11, text, 10, LEISE, anker="w", breite=410)
        self._knopf(300, 552, 220, "Los geht’s", self.loslegen, haupt=True)
        self._text(300, 604, "Dein Computer kann nebenbei ganz normal weiterlaufen.", 9, LEISE)

    def loslegen(self) -> None:
        self._seite("arbeit", "Ich richte alles ein", "Lehn dich zurück, ich mache das schon.")
        self.schritt, self.ziel_anteil, self.anteil = 0, 0.0, 0.0
        self.protokoll.clear()
        self._kasten_leeren()
        self._rund(60, 290, 540, 462, 18, fill=FLAECHE, outline=RAND, tags="seite")
        self.zeilen = []
        for i, name in enumerate(SCHRITTE):
            y = 319 + i * 38
            kreis = self.c.create_oval(*(self.px(v) for v in (86, y - 10, 106, y + 10)), width=self.px(2), tags="seite")
            haken = self.c.create_line(*(self.px(v) for v in (91, y, 95, y + 4, 102, y - 4)), width=self.px(2),
                                       fill=GRUND, capstyle="round", joinstyle="round", state="hidden", tags="seite")
            self.zeilen.append((kreis, haken, self._text(122, y, name, 11, anker="w", breite=380)))
        self.balken = self._rund(60, 486, 540, 498, 6, fill=FLAECHE, tags="seite")
        self.fuellung = None
        self.prozent = self._text(540, 518, "0 %", 10, LILA, fett=True, anker="e")
        self.satz = self._text(60, 518, "", 10, LEISE, anker="w", breite=420)
        self.knopf_details = self._knopf(205, 582, 170, "Details ausblenden" if self.details_auf else "Details ansehen",
                                         self.details)
        self._knopf(395, 582, 170, "Anhalten", self.anhalten)
        self._schritte_malen()
        e = self.einrichtung = Einrichtung(self.wurzel, lambda *a: self.post.put((e, "stand", a)),
                                           lambda z: self.post.put((e, "zeile", z)))
        threading.Thread(target=self._arbeiten, args=(e,), daemon=True).start()

    def _arbeiten(self, e: Einrichtung) -> None:
        try:
            e.ausfuehren()
            self.post.put((e, "fertig", None))
        except Angehalten:
            self.post.put((e, "angehalten", None))
        except Panne as p:
            self.post.put((e, "panne", p))
        except Exception as x:
            self.post.put((e, "zeile", f"{type(x).__name__}: {x}"))
            self.post.put((e, "panne", panne_aus(str(x))))

    def fertig(self) -> None:
        self._details_zu()
        self._seite("fertig", "Alles bereit!", "NemiCLI ist eingerichtet und freut sich auf dich.")
        self._rund(60, 300, 540, 470, 18, fill=FLAECHE, outline=RAND, tags="seite")
        self._text(300, 332, "So geht es gleich weiter", 11, fett=True)
        for i, (befehl, text) in enumerate((("/einrichten", "holt, was für Bilder und lokale KI noch fehlt"),
                                            ("/model", "hier wählst du deine KI aus"),
                                            ("/", "zeigt dir alles, was ich kann"))):
            y = 368 + i * 33
            self.c.itemconfig(self._text(88, y, befehl, 11, ROSA, anker="w"), font=("Consolas", 12))
            self._text(205, y, text, 10, LEISE, anker="w", breite=320)
        self._knopf(300, 530, 240, "NemiCLI starten", self.starten, haupt=True)
        self._text(300, 584, "Später genügt ein Doppelklick auf installer.bat, dann startet NemiCLI sofort.", 9, LEISE)

    def panne(self, p: Panne) -> None:
        self._seite("panne", "Oh, da hakt etwas", "Keine Sorge, es ist nichts kaputt.")
        self._rund(60, 300, 540, 440, 18, fill=FLAECHE, outline=RAND, tags="seite")
        self._text(300, 324, p.was, 12, fett=True, anker="n", breite=430)
        self._text(300, 372, p.rat, 11, LEISE, anker="n", breite=430)
        self._knopf(300, 500, 240, "Noch einmal versuchen", self.loslegen, haupt=True)
        self.knopf_details = self._knopf(205, 566, 170, "Details ausblenden" if self.details_auf else "Details ansehen",
                                         self.details)
        self._knopf(395, 566, 170, "Schließen", self.schliessen)

    def pause(self) -> None:
        self._details_zu()
        self._seite("willkommen", "Angehalten", "Kein Problem. Was schon da ist, bleibt da.")
        self._knopf(300, 360, 240, "Weitermachen", self.loslegen, haupt=True)
        self._knopf(300, 420, 240, "Schließen", self.schliessen)

    # ---- Taten
    def anhalten(self) -> None:
        if self.einrichtung:
            self.einrichtung.anhalten()
            self.einrichtung = None
        self.pause()

    def schliessen(self) -> None:
        if self.einrichtung:
            self.einrichtung.anhalten()
        self.f.destroy()

    def starten(self) -> None:
        self.ergebnis = STARTEN
        self.f.destroy()

    def details(self) -> None:
        if self.details_auf:
            self._details_zu()
        else:
            self.details_auf = True
            self.f.geometry(f"{self.px(self.B)}x{self.px(self.H + self.H_DETAILS)}")
            self.kasten.pack(fill="both", expand=True, padx=self.px(16), pady=(0, self.px(16)))
        self.c.itemconfig(self.knopf_details, text="Details ausblenden" if self.details_auf else "Details ansehen")

    def _details_zu(self) -> None:
        self.details_auf = False
        self.kasten.pack_forget()
        self.f.geometry(f"{self.px(self.B)}x{self.px(self.H)}")

    def _kasten_leeren(self) -> None:
        self.kasten.config(state="normal")
        self.kasten.delete("1.0", "end")
        self.kasten.config(state="disabled")

    # ---- Takt
    def _schritte_malen(self) -> None:
        for i, (kreis, haken, name) in enumerate(self.zeilen):
            fertig, dran = i < self.schritt, i == self.schritt
            self.c.itemconfig(kreis, fill=GRUEN if fertig else FLAECHE, outline=GRUEN if fertig else LILA if dran else RAND)
            self.c.itemconfig(haken, state="normal" if fertig else "hidden")
            self.c.itemconfig(name, fill=TEXT if fertig or dran else LEISE)

    def _balken_malen(self) -> None:
        if self.fuellung:
            self.c.delete(self.fuellung)
        self.fuellung = self._rund(60, 486, 72 + 468 * self.anteil, 498, 6, fill=LILA, tags="seite")
        self.c.itemconfig(self.prozent, text=f"{self.anteil:.0%}".replace("%", " %"))

    def _post_lesen(self) -> None:
        neu = []
        while True:
            try:
                wer, art, was = self.post.get_nowait()
            except queue.Empty:
                break
            if wer is not self.einrichtung:                  # Nachzügler eines angehaltenen Laufs
                continue
            if art == "zeile":
                neu.append(was)
            elif art == "stand":
                schritt, anteil, text = was
                self.ziel_anteil = max(self.ziel_anteil, gesamt(schritt, anteil))
                if schritt != self.schritt:
                    self.schritt = schritt
                    self._schritte_malen()
                self.c.itemconfig(self.satz, text=text)
            else:
                self.einrichtung = None
                if art == "fertig":
                    self.fertig()
                elif art == "panne":
                    self.panne(was)
                else:
                    self.pause()
        if neu:
            self.protokoll += neu
            unten = self.kasten.yview()[1] > 0.98
            self.kasten.config(state="normal")
            self.kasten.insert("end", "\n".join(neu) + "\n")
            self.kasten.config(state="disabled")
            if unten:
                self.kasten.see("end")

    def _takt(self) -> None:
        self._post_lesen()
        self._kugel_malen(time.perf_counter())
        if self.zustand == "arbeit" and abs(self.ziel_anteil - self.anteil) > 0.0005:
            self.anteil += (self.ziel_anteil - self.anteil) * 0.12
            self._balken_malen()
        self.f.after(40, self._takt)


def main() -> int:
    if "--text" not in sys.argv:
        try:
            import tkinter
            _dpi_an()
            fenster = Fenster(tkinter)
        except Exception as x:                               # Python ohne tkinter, keine Anzeige (TclError)
            print(f"  Das Fenster geht hier nicht ({type(x).__name__}), ich mache im Text weiter.")
        else:
            fenster.f.mainloop()
            return fenster.ergebnis
    return als_text()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
