"""
deinstallieren.py - NemiCLI-Deinstallieren.exe: Fenster zum Deinstallieren (tkinter, eine kleine Datei).

Liegt im Programmordner und wird von Windows unter „Apps“ gestartet. Eine laufende exe kann sich nicht selbst
löschen: Sie kopiert sich deshalb in einen Temp-Ordner und macht von dort weiter (--aus <Programmordner>).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import aufspielen as A
import entfernen as E
import windowseintrag as W

KOPIE = "NemiCLI-Deinstallation-"
GRUND, KARTE, TEXT, LEISE, AKZENT, ROT = "#17131f", "#221c2e", "#f2edf8", "#a99fba", "#8b5cf6", "#b3364a"


def alte_kopien_weg() -> None:
    for p in Path(tempfile.gettempdir()).glob(KOPIE + "*"):
        shutil.rmtree(p, ignore_errors=True)


def umziehen(ordner: Path) -> None:
    alte_kopien_weg()
    ziel = Path(tempfile.mkdtemp(prefix=KOPIE)) / W.DEINSTALLIERER
    shutil.copy2(sys.executable, ziel)
    umgebung = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")     # die Kopie packt sich selbst aus
    subprocess.Popen([str(ziel), "--aus", str(ordner)], cwd=str(ziel.parent), env=umgebung)


def beenden(ordner: Path) -> list[str]:
    """Programme aus dem Programmordner beenden; gibt zurück, was danach noch läuft."""
    import psutil
    wurzel, eigene = ordner.resolve(), []
    for p in psutil.process_iter(["exe"]):
        try:
            if p.info.get("exe") and Path(p.info["exe"]).resolve().is_relative_to(wurzel):
                p.terminate()
                eigene.append(p)
        except (psutil.Error, OSError, ValueError):
            continue
    psutil.wait_procs(eigene, timeout=8)
    return A.laeuft(ordner)


def fenster(ordner: Path) -> int:
    import ctypes
    import tkinter as tk
    from tkinter import messagebox
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    plan = E.planen(ordner)
    win = tk.Tk()
    win.title("NemiCLI deinstallieren")
    win.configure(bg=GRUND, padx=26, pady=22)
    win.resizable(False, False)
    symbol = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "nemicli.ico"
    if symbol.is_file():
        win.iconbitmap(str(symbol))
    breite = int(win.winfo_fpixels("1i") * 5.6)

    def zeile(eltern, text, groesse=10, farbe=TEXT, fett=False, abstand=(0, 0)):
        w = tk.Label(eltern, text=text, font=("Segoe UI", groesse, "bold" if fett else "normal"), fg=farbe,
                     bg=eltern["bg"], justify="left", anchor="w", wraplength=breite)
        w.pack(fill="x", pady=abstand)
        return w

    zeile(win, "NemiCLI deinstallieren", 17, fett=True)
    build = A.build_von(ordner)
    zeile(win, f"Version {build} · {ordner}", 9, LEISE, abstand=(2, 14))
    zeile(win, "Entfernt werden das Programm, Python und PyTorch von NemiCLI, der Autostart, das Rechtsklick-Menü, die "
               "Verknüpfungen, der PATH-Eintrag und der Eintrag unter „Apps“.", abstand=(0, 12))
    privat, modelle = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    schalter = []
    for var, titel, text in (
            (privat, "Private Daten behalten?", "Chats, Bilder, Persönlichkeiten, Gedächtnis, Einstellungen und API-Schlüssel.\n"
                                               f"Ordner: {plan.daten}"),
            (modelle, "KI-Modelle behalten?", f"Heruntergeladene Modelle.\nOrdner: {plan.modelle / 'KI-Modelle'}")):
        karte = tk.Frame(win, bg=KARTE, padx=14, pady=10)
        karte.pack(fill="x", pady=(0, 10))
        k = tk.Checkbutton(karte, text=titel, variable=var, font=("Segoe UI", 11, "bold"), fg=TEXT, bg=KARTE, anchor="w",
                           selectcolor=GRUND, activebackground=KARTE, activeforeground=TEXT, highlightthickness=0, bd=0)
        k.pack(fill="x")
        schalter.append(k)
        zeile(karte, text, 9, LEISE, abstand=(2, 0))
    stand = zeile(win, "", 10, abstand=(4, 10))
    leiste = tk.Frame(win, bg=GRUND)
    leiste.pack(fill="x")

    def knopf(text, farbe, tun):
        k = tk.Button(leiste, text=text, command=tun, font=("Segoe UI", 10, "bold"), fg=TEXT, bg=farbe, bd=0, padx=18, pady=8,
                      activebackground=farbe, activeforeground=TEXT, disabledforeground=LEISE, cursor="hand2")
        k.pack(side="right", padx=(10, 0))
        return k

    lage = {"laeuft": False, "ergebnis": None, "schritt": ""}

    def arbeiten():
        try:
            lage["ergebnis"] = E.entfernen(plan, privat.get(), modelle.get(),
                                           fortschritt=lambda t: lage.update(schritt=t))
        except Exception as x:
            lage["ergebnis"] = E.Ergebnis(fehler=[f"{type(x).__name__}: {x}"])

    def warten():
        if lage["ergebnis"] is None:
            stand.config(text="Entferne: " + lage["schritt"])
            win.after(150, warten)
            return
        e, lage["laeuft"] = lage["ergebnis"], False
        teile = ["✔ NemiCLI ist deinstalliert." if not e.fehler else "⚠ Nicht alles ließ sich entfernen:"]
        teile += e.fehler[:6]
        if e.bleibt:
            teile += ["", "Das bleibt stehen:"] + e.bleibt[:6]
        stand.config(text="\n".join(teile))
        zu.config(text="Schließen", state="normal")
        if e.fehler:
            los.config(text="Nochmal versuchen", state="normal")
        else:
            los.pack_forget()

    def starten():
        laufend = A.laeuft(ordner)
        if laufend:
            if not messagebox.askyesno("NemiCLI deinstallieren", "NemiCLI läuft noch:\n" + "\n".join(laufend[:8]) +
                                       "\n\nJetzt beenden und weitermachen? Ungespeichertes geht dabei verloren.", parent=win):
                return
            if (noch := beenden(ordner)):
                stand.config(text="⚠ Das ließ sich nicht beenden: " + ", ".join(noch[:5]))
                return
        weg = ([f"Private Daten in {plan.daten}"] if not privat.get() else []) + (
            [f"KI-Modelle in {plan.modelle}"] if not modelle.get() else [])
        if weg and not messagebox.askyesno("Endgültig löschen?", "Das wird endgültig gelöscht, ohne Papierkorb:\n\n" +
                                           "\n".join(weg) + "\n\nWirklich löschen?", icon="warning", default="no", parent=win):
            return
        for w in (*schalter, los, zu):
            w.config(state="disabled")
        lage.update(laeuft=True, ergebnis=None, schritt="")
        threading.Thread(target=arbeiten, daemon=True).start()
        warten()

    def schliessen():
        if not lage["laeuft"]:                   # mitten im Löschen nicht abbrechen
            win.destroy()

    los = knopf("Deinstallieren", ROT, starten)
    zu = knopf("Abbrechen", KARTE, schliessen)
    win.protocol("WM_DELETE_WINDOW", schliessen)
    if "--bild" in sys.argv:                     # Prüfung des Baus: Fenster kurz zeigen, nichts tun
        win.after(1500, win.destroy)
    win.mainloop()
    return 0


def main() -> int:
    if "--aus" in sys.argv:
        ordner = Path(sys.argv[sys.argv.index("--aus") + 1]).resolve()
        ende = time.monotonic() + 15             # die exe im Programmordner endet gleich
        while time.monotonic() < ende and any(W.DEINSTALLIERER in n for n in A.laeuft(ordner)):
            time.sleep(0.3)
    else:
        ordner = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    if not (A.ist_installation(ordner) or (ordner / W.DEINSTALLIERER).is_file()):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"In {ordner} liegt kein NemiCLI.", "NemiCLI deinstallieren", 0x30)
        return 1
    if "--aus" not in sys.argv and "--bild" not in sys.argv:
        umziehen(ordner)
        return 0
    return fenster(ordner)


if __name__ == "__main__":
    raise SystemExit(main())
