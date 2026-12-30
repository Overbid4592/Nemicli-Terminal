# -*- mode: python ; coding: utf-8 -*-
"""
NemiCLI.spec - Bauplan für die NemiCLI.exe (PyInstaller).

Bauen:   python build_exe.py        (empfohlen, prüft alles vorher)
oder:    pyinstaller NemiCLI.spec --noconfirm

Was NICHT mit reinkommt: torch, numpy, safetensors, opencv, Pillow, rembg, onnxruntime, ruff.
Die brauchen der GGUF-Motor, Krea 2 und das Gedächtnis, zusammen mehrere GB.
NemiCLI holt sie sich zur Laufzeit aus dem venv (siehe engines/extlibs.py);
welcher pip-Befehl dafür der richtige ist, sagt /systemcheck.
"""

from pathlib import Path

ROOT = Path(SPECPATH)

# Die Module liegen in Kategorie-Ordnern, werden aber flach importiert
# (import ui, import models ...) - deshalb kommen die Ordner in den Suchpfad.
SUBDIRS = ["core", "engines", "tools", "ui"]
PATHEX = [str(ROOT)] + [str(ROOT / d) for d in SUBDIRS + ["Hauptprogramm"]]

# Alles, was flach importiert wird - explizit nennen, damit auch die
# Imports mitkommen, die erst mitten im Code passieren (import foldersense ...).
HIDDEN = []
for d in SUBDIRS:
    for f in sorted((ROOT / d).glob("*.py")):
        if not f.name.startswith("_"):
            HIDDEN.append(f.stem)
# Eigener GGUF-Motor (Paket im Programm-Ordner); torch kommt zur Laufzeit aus dem venv.
HIDDEN += ["ggufengine"] + ["ggufengine." + ".".join(f.relative_to(ROOT / "ggufengine").with_suffix("").parts)
                             for f in sorted((ROOT / "ggufengine").rglob("*.py")) if f.stem != "__init__"]
HIDDEN += ["ggufengine.models"]
# LoRA-Motor (Coding-LoRA, getrennt vom GGUF-Motor)
HIDDEN += ["loramotor"] + ["loramotor." + f.stem for f in sorted((ROOT / "loramotor").glob("*.py"))
                           if f.stem != "__init__"]
# Installations-Assistent: Gespräch und Gemma-Anbindung; Lernstoff/Training bleiben in der Werkstatt
HIDDEN += ["einrichtungshelfer"] + ["einrichtungshelfer." + m for m in ("schema", "gespraech", "gemmahelfer")]
EXCLUDES_HELFER = ["einrichtungshelfer." + m for m in ("daten", "daten_notfall", "gemmalernstoff")]
# NemiView: eigener App-Viewer (JavaScript-Interpreter, HTML/CSS, Fenster) – reines Python
HIDDEN += ["nemiview"] + ["nemiview." + f.stem for f in sorted((ROOT / "nemiview").glob("*.py")) if f.stem != "__init__"]
# Wache: alle Module, auch die erst mitten im Code geladenen (termin, kimodell …)
HIDDEN += ["wache"] + ["wache." + f.stem for f in sorted((ROOT / "tools" / "wache").glob("*.py")) if f.stem != "__init__"]
# Nemi Office: Formate und Formel-Rechner (reines Python)
HIDDEN += ["buero"] + ["buero." + f.stem for f in sorted((ROOT / "tools" / "buero").glob("*.py")) if f.stem != "__init__"]
# main.py ist auf vier Dateien verteilt; die Teile (Hauptprogramm/) lädt main._teil_laden (kein import)
HIDDEN += ["main_dienste", "main_befehle", "main_start"]
# Porträt-Motor (LivePortrait-Nachbau) – Paket unter engines/
HIDDEN += ["liveportrait"] + ["liveportrait." + f.stem for f in sorted((ROOT / "engines" / "liveportrait").glob("*.py"))
                              if f.stem != "__init__"]
# Weitere Bild-Motoren (Z-Image …) – Paket unter engines/
HIDDEN += ["bildmotoren"] + ["bildmotoren." + f.stem for f in sorted((ROOT / "engines" / "bildmotoren").glob("*.py"))
                             if f.stem != "__init__"]
# Musik-Motor (ACE-Step 1.5) – Paket unter engines/, Fenster für /musik
HIDDEN += ["musik", "musik_fenster"] + ["musik." + f.stem for f in sorted((ROOT / "engines" / "musik").glob("*.py"))
                                        if f.stem != "__init__"]
HIDDEN += [
    "anthropic", "openai", "httpx", "httpcore", "h11", "certifi",
    "dotenv", "rich", "prompt_toolkit",
    "textual",                     # Vollbild-Oberfläche (ui/screen_tx.py)
    "pyte",                        # eigenes Terminal-Fenster (ui/terminal_fenster.py)
    "tkinter",                     # Ordner-Auswahl (core/reich.py, /start)
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",   # Wache: Kugel, Chat, Tray (oberflaeche.py)
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickControls2", "PySide6.QtQuickWidgets",
    "quickbasis", "control_quick", "gui_quick", "office_quick", "charakter_quick", "bildwerkstatt", "atelier_quick", "galerie_quick", "motive_quick", "lora_quick", "zeitplan_quick", "cockpit_quick", "musik_quick", "entpacken_quick", "kompass_quick", "kopf_quick", "wache_quick", "termin_quick", "kern_quick",       # Fenster mit Qt Quick / QML
    "encodings.oem", "encodings.cp850", "encodings.cp1252",   # Konsolen-Ausgabe
]

# Die KOMPLETTE Standard-Bibliothek mitnehmen (kostet nur ein paar MB).
# Grund: torch & Co. werden später von außen dazugeladen (extlibs.py)
# und benutzen Standard-Module, die NemiCLI selbst nie anfasst - fehlt eines,
# stirbt der Import mit "No module named 'timeit'" o.ä.
import sys as _sys
_NUR_UNIX = {"nis", "ossaudiodev", "spwd", "crypt", "termios", "tty", "pty",
             "fcntl", "grp", "pwd", "posix", "syslog", "readline", "resource",
             "curses", "_curses", "grp", "asyncio.unix_events"}
_UNNOETIG = {"antigravity", "this", "idlelib", "turtle", "turtledemo",
             "test", "lib2to3", "pydoc_data", "ensurepip", "venv"}
_STDLIB = [m for m in _sys.stdlib_module_names
           if not m.startswith("_") and m not in _NUR_UNIX and m not in _UNNOETIG]
HIDDEN += _STDLIB

# Bei Paketen (unittest, email, ctypes ...) reicht der Name nicht - die
# Unter-Module (unittest.mock!) müssen einzeln benannt werden.
from PyInstaller.utils.hooks import collect_submodules
HIDDEN += collect_submodules("textual")          # Widgets werden dynamisch geladen
# Pakete, die die exe mitbringt UND torch & Co. aus dem venv benutzen: Die exe-Fassung
# wird zuerst gefunden – fehlt ihr ein Untermodul (tqdm.contrib), bricht der Import im venv ab.
# Deshalb vollständig mitnehmen.
for _geteilt in ("tqdm", "packaging", "requests", "jinja2", "yaml"):
    HIDDEN += collect_submodules(_geteilt)
for _pkg in _STDLIB:
    try:
        HIDDEN += collect_submodules(_pkg)
    except Exception:
        pass
HIDDEN = sorted(set(HIDDEN))

# Mitgelieferte Dateien (Daten, kein Code).
DATAS = [(str(ROOT / "Einstellungen" / "allowlist.json"), "."),
         (str(ROOT / "core" / "netzzwang.py"), ".")]      # Quelle für den Netz-Zwang in Python-Kindprozessen
# Momentaufnahme der Schutzliste (build_exe.py lädt sie vor dem Bau; nur Kürzel, keine Adressen)
for _moment in ("schutzliste_moment.bin", "schutzliste_moment.json"):
    if (ROOT / "build" / _moment).is_file() and (ROOT / "build" / _moment).stat().st_size:
        DATAS.append((str(ROOT / "build" / _moment), "."))
for extra in ("README.md", "CHANGELOG.md", "LICENSE", ".env.example", "requirements.txt", "nemicli.ico", "office.ico"):
    if (ROOT / extra).exists():
        DATAS.append((str(ROOT / extra), "."))
DATAS.append((str(ROOT / "engines" / "liveportrait" / "LIZENZ.txt"), "liveportrait"))   # MIT-Hinweis des Originals
DATAS.append((str(ROOT / "engines" / "musik" / "LIZENZ.txt"), "musik"))                 # MIT-Hinweise der Vorbilder
# Unpackt als rohe .py: tools/entpacken.py lädt sie nur mit passender SHA-256; dazu die MIT-Lizenz
DATAS.append((str(ROOT / "tools" / "unpackt.py"), "tools"))
DATAS.append((str(ROOT / "tools" / "unpackt_LICENSE.txt"), "tools"))
DATAS.append((str(ROOT / "tools" / "krea2_LICENSE.pdf"), "tools"))      # legt lorapaket.py jedem LoRA-Paket bei
for _vorlage in sorted((ROOT / "appstore_vorlagen").rglob("*")):                         # Beispiel-Apps des Appstores
    if _vorlage.is_file() and "__pycache__" not in _vorlage.parts:
        DATAS.append((str(_vorlage), str(_vorlage.parent.relative_to(ROOT)).replace("\\", "/")))
for _qml in sorted((ROOT / "ui" / "qml").rglob("*")):                   # QML-Bausteine und -Fenster (quickbasis.py)
    if _qml.is_file():
        DATAS.append((str(_qml), str(_qml.parent.relative_to(ROOT)).replace("\\", "/")))
for _db in sorted((ROOT / "ggufengine" / "daten").glob("*.json")):      # Modell-Datenbank
    DATAS.append((str(_db), "ggufengine/daten"))
for _liste in sorted((ROOT / "tools" / "wache" / "daten").glob("*.txt")):   # Prüfsummen für treiberliste.py + Lizenz
    DATAS.append((str(_liste), "wache/daten"))
# LoRA des Gemma-Helfers + LIZENZ.txt: feste Liste statt Glob – eine dort abgelegte fremde oder aus Nutzerdaten
# trainierte LoRA kommt so nie ins Paket.
for _zusatz in ("LIZENZ.txt", "gemma-4-E2B-it-Q4_K_M.safetensors", "gemma-4-E4B-it-Q4_K_M.safetensors"):
    if (ROOT / "einrichtungshelfer" / "lora" / _zusatz).is_file():
        DATAS.append((str(ROOT / "einrichtungshelfer" / "lora" / _zusatz), "einrichtungshelfer/lora"))

# Version als Datei in die exe: Das Setup liest sie, ohne das Programm zu starten (aufspielen.BUILD_DATEI).
_sys.path.insert(0, str(ROOT / "core"))
import version as _version
_BUILD_TXT = ROOT / "build" / "build.txt"
_BUILD_TXT.parent.mkdir(parents=True, exist_ok=True)
_BUILD_TXT.write_text(_version.nummer() + "\n", encoding="utf-8")
DATAS.append((str(_BUILD_TXT), "."))

# Bewusst draußen: die schweren Bild-Pakete (siehe Kopf) und Bau-Werkzeug.
EXCLUDES = [
    "torch", "torchvision", "torchaudio", "diffusers", "transformers",
    "numpy", "scipy", "cv2", "PIL", "safetensors", "accelerate",
    "tokenizers",                  # nur mit torch/transformers aus dem venv genutzt: dieselbe Fassung wie diese
    "matplotlib", "pandas", "IPython", "pytest", "setuptools", "pip",
    "ruff",                        # Programm im venv; extlibs bindet es zur Laufzeit ein
    # Freistellen (rembg) und Porträt (onnxruntime) brauchen numpy aus dem venv: ganz von dort, nicht gemischt
    # (requirements.txt – /einrichten und /update holen sie ins venv)
    "rembg", "onnxruntime", "pymatting", "numba", "llvmlite", "skimage",
] + EXCLUDES_HELFER

class AnalysisTeile(Analysis):
    """Sucht zuerst in Hauptprogramm/: PyInstaller stellt sonst den Ordner von main.py voran, und gleichnamige
    Platzhalter dort verdecken die echten Teile."""

    def _extend_pathex(self, spec_pathex, scripts):
        teile = str(ROOT / "Hauptprogramm")
        return [teile] + [p for p in super()._extend_pathex(spec_pathex, scripts) if p != teile]


a = AnalysisTeile(
    ["main.py"],
    pathex=PATHEX,
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)

for _name, _quelle, _ in a.pure:
    if _name in ("main_dienste", "main_befehle", "main_start") and Path(_quelle).parent.name != "Hauptprogramm":
        raise SystemExit(f"ABBRUCH: {_name} kommt aus {_quelle} statt aus Hauptprogramm/.")

# Qt-Teile, die NemiCLI nicht benutzt (rund 45 MB): Die Fenster nehmen nur den Stil Basic, keine QML-Dialoge und keine
# Qt-Übersetzungen. opengl32sw.dll bleibt – Rückfall für Rechner ohne Grafiktreiber.
import re as _re
_QT_WEG = _re.compile(
    r"(?i)^PySide6/(?:translations/|plugins/(?:qmltooling/|generic/qtuiotouch|platforms/(?:qdirect2d|qminimal)\.)|"
    r"qml/(?:Qt/|QtTest/|QtNetwork/|QtQml/(?:XmlListModel|DesignSupport)/|"
    r"QtQuick/(?:Dialogs|LocalStorage|NativeStyle|Particles|Timeline|VectorImage|VirtualKeyboard|tooling)/|"
    r"QtQuick/Controls/(?:FluentWinUI3|Fusion|Imagine|Material|Native|Universal|Windows|designer)/|.*\.qmltypes$)|"
    r"Qt6(?:Labs\w*|QmlDesignSupport|QmlLocalStorage|QmlNetwork|QmlXmlListModel|"
    r"QuickControls2(?:FluentWinUI3|Fusion|Imagine|Material|Native|Universal|Windows)\w*|"
    r"QuickDialogs2\w*|QuickNativeStyle|QuickParticles|QuickTest|QuickTimeline\w*|QuickVectorImage\w*|Sql|Test)\.dll$)")
a.binaries = [e for e in a.binaries if not _QT_WEG.match(e[0].replace("\\", "/"))]
a.datas = [e for e in a.datas if not _QT_WEG.match(e[0].replace("\\", "/"))]

pyz = PYZ(a.pure)

# exe + Ordner NemiCLIT2 statt einer einzigen Datei: Eine exe, die sich bei
# jedem Start in den Temp-Ordner entpackt und von dort Code ausführt, ist ein
# Schädlingsmuster – der Virenschutz nimmt sie deshalb samt der zuletzt
# geschriebenen Quelldateien in Quarantäne.
# Python, Bibliotheken und Code liegen in NemiCLIT2 (sys._MEIPASS), Daten nie.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    contents_directory="NemiCLIT2",
    name="NemiCLIc",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,                  # NemiCLI IST ein Terminal-Programm
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "nemicli.ico") if (ROOT / "nemicli.ico").exists() else None,
)

# NemiCLI.exe ist die Fenster-App (ohne Konsole): Doppelklick öffnet das eigene
# Terminal-Fenster; Wache, Vollscan und Aufträge laufen darüber ohne Terminal.
# NemiCLIc.exe (oben, mit Konsole) läuft darin bzw. für --selftest/--version.
exe_w = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    contents_directory="NemiCLIT2",
    name="NemiCLI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "nemicli.ico") if (ROOT / "nemicli.ico").exists() else None,
)

coll = COLLECT(
    exe,
    exe_w,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NemiCLI",
)
