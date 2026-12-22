"""Quelltext von main.py samt seiner Teile – für Tests, die den Code von main.py lesen."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEILE = ("main.py", "Hauptprogramm/main_dienste.py", "Hauptprogramm/main_befehle.py", "Hauptprogramm/main_start.py")
if str(ROOT / "Hauptprogramm") not in sys.path:                   # vorn wie in main.py: vor alten main_*.py im Hauptordner
    sys.path.insert(0, str(ROOT / "Hauptprogramm"))


def text() -> str:
    return "\n".join((ROOT / t).read_text(encoding="utf-8-sig") for t in TEILE)
