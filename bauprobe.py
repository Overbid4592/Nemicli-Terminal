"""
bauprobe.py - Kopiert den fertigen Bau an einen Testort und legt den signierten Nachweis daneben.

Aufruf:   python bauprobe.py ZIEL [--zweck "Selbsttest"] [--stunden 24] [--nur-nachweis]

ZIEL ist ein neuer Ordner; darin entsteht NemiCLI/ aus dist/NemiCLI. Der Nachweis (tools/wache/nachweis.py) belegt
der Wache, dass die Kopie unverändert aus diesem Bau stammt. --nur-nachweis stellt ihn für eine vorhandene Kopie
aus; sie muss dem Bau in dist/NemiCLI gleichen.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "core")]

import build_exe  # noqa: E402


def ausstellen(ordner: Path, zweck: str, stunden: float) -> str:
    """Nachweis schreiben, signieren und gegenprüfen. Rückgabe: der Befund; RuntimeError, wenn er nicht gilt."""
    from wache import herkunft, nachweis
    if nachweis.ordner_summe(ordner) != nachweis.ordner_summe(build_exe.ZIEL):
        raise RuntimeError(f"{ordner} gleicht nicht dem Bau in {build_exe.ZIEL}")
    exe = ordner / "NemiCLI.exe"
    version = (ordner / nachweis.BEIWERK / "build.txt").read_text(encoding="utf-8").strip()
    datei = ordner / nachweis.DATEI_NAME
    datei.write_bytes(nachweis.inhalt(ordner, version, zweck, stunden).encode("utf-8-sig"))
    meldung = build_exe.signieren([datei])
    b = nachweis.pruefen(str(exe), abdruck=str(herkunft.signatur(str(exe)).get("abdruck") or ""))
    if b is None or not b["gueltig"]:
        datei.unlink(missing_ok=True)
        raise RuntimeError(f"Nachweis gilt nicht: {(b or {}).get('grund', 'fehlt')} · Signatur: {meldung}")
    return nachweis.satz(b)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Bauprobe mit signiertem Nachweis anlegen")
    p.add_argument("ziel", type=Path)
    p.add_argument("--zweck", default="Selbsttest")
    p.add_argument("--stunden", type=float, default=24)
    p.add_argument("--nur-nachweis", action="store_true")
    a = p.parse_args(argv)
    ordner = a.ziel.resolve() / "NemiCLI"
    try:
        if not a.nur_nachweis:
            if ordner.exists():
                print(f"Gibt es schon: {ordner}")
                return 1
            shutil.copytree(build_exe.ZIEL, ordner)
        print(ausstellen(ordner, a.zweck, a.stunden))
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Fehlgeschlagen: {exc}")
        return 1
    print(ordner / "NemiCLI.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
