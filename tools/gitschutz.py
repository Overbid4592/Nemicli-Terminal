"""gitschutz.py – git in fremden Ordnern (Sandbox, Entpackt, Daten) ohne Programme aus dem Repo.

git startet Programme, die ein Repo mitbringt oder auslöst: Clean-/Smudge-Filter und Diff-Treiber über
gitattributes, Hooks, fsmonitor, gpg. In eigenen Projekten bleibt alles, wie es ist (z. B. Git LFS); in fremden
Ordnern bekommt jeder git-Aufruf des Befehls über die Umgebung:

  GIT_ATTR_SOURCE = leerer Baum      gitattributes aus dem Arbeitsordner gelten nicht (git >= 2.40)
  GIT_CONFIG_*                       Hooks, fsmonitor, globale attributes, gpg und ext:: abgeschaltet

$GIT_DIR/info/attributes liest git trotzdem – steht dort etwas, läuft git in diesem Ordner nicht (befund).
Die Umgebung wirkt auf jeden git-Aufruf des Befehls, auch in Skripten und Ketten.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

LEERER_BAUM = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
EINSTELLUNGEN = (("core.hooksPath", "NUL"), ("core.fsmonitor", "false"), ("core.attributesFile", "NUL"),
                 ("gpg.program", "NUL"), ("gpg.openpgp.program", "NUL"), ("gpg.x509.program", "NUL"),
                 ("gpg.ssh.program", "NUL"), ("log.showSignature", "false"), ("protocol.ext.allow", "never"))
_GIT = re.compile(r"(?i)(?<![\w.-])git(?:\.exe)?(?![\w.\\/-])")     # auch mit vollem Pfad davor
_PFAD = re.compile(r"\"([^\"]+)\"|'([^']+)'|((?:[a-zA-Z]:)?[^\s\"';|&()]*[\\/][^\s\"';|&()]*)")
# Ziele ohne Schrägstrich: git -C repo, --git-dir=x, --work-tree x, cd repo, Set-Location repo …
_ZIEL = re.compile(r"(?i)(?:(?<![\w-])-C|--(?:git-dir|work-tree)|(?:(?:^|[;|&(])\s*+|[\r\n][^\S\r\n]*+)(?:cd|chdir|sl|set-location|"
                   r"push-location|pushd))(?:\s+|=)(\"[^\"]+\"|'[^']+'|[^\s;|&()]+)")
_STUFEN_MAX = 40


def ruft_git(befehl: str) -> bool:
    return bool(_GIT.search(befehl or ""))


def _fremder_ort(p: Path) -> bool:
    try:
        import sicherheit
        return sicherheit._fremder_ort(p)
    except Exception:
        return False


def _pfade(befehl: str, ordner: Path) -> list[Path]:
    """Pfade, die im Befehl stehen (relativ zum Arbeitsordner aufgelöst; Netzwerkpfade nie)."""
    aus = []
    roh_liste = [next((g for g in m.groups() if g), "") for m in _PFAD.finditer(befehl or "")]
    roh_liste += [m.group(1).strip("\"'") for m in _ZIEL.finditer(befehl or "")]
    for roh in roh_liste:
        roh = roh.strip()
        if not roh or roh.startswith(("\\\\", "//")) or "://" in roh:
            continue
        try:
            p = Path(os.path.expandvars(roh)).expanduser()
            aus.append((p if p.is_absolute() else ordner / p).resolve())
        except (OSError, ValueError):
            continue
    return aus


def fremd(ordner: Path, befehl: str = "") -> bool:
    """Läuft der Befehl in einem fremden Ordner oder zeigt er in einen?"""
    return _fremder_ort(Path(ordner)) or any(_fremder_ort(p) for p in _pfade(befehl, Path(ordner)))


def umgebung(env: dict) -> dict:
    """Kopie von `env` mit dem Schutz; vorhandene GIT_CONFIG_*-Einträge bleiben davor stehen."""
    neu = dict(env)
    try:
        start = max(0, int(neu.get("GIT_CONFIG_COUNT") or 0))
    except ValueError:
        start = 0
    for i, (schluessel, wert) in enumerate(EINSTELLUNGEN, start):
        neu[f"GIT_CONFIG_KEY_{i}"] = schluessel
        neu[f"GIT_CONFIG_VALUE_{i}"] = wert
    neu["GIT_CONFIG_COUNT"] = str(start + len(EINSTELLUNGEN))
    neu["GIT_ATTR_SOURCE"] = LEERER_BAUM
    return neu


def _git_ordner(start: Path) -> Path | None:
    """Der .git-Ordner des Repos, in dem `start` liegt (aufwärts gesucht)."""
    p = start if start.is_dir() else start.parent
    for _ in range(_STUFEN_MAX):
        kandidat = p / ".git"
        if kandidat.is_dir():
            return kandidat
        if p.parent == p:
            return None
        p = p.parent
    return None


def befund(ordner: Path, befehl: str = "") -> str | None:
    """Grund, warum git hier nicht laufen darf – oder None. Geprüft wird info/attributes jedes Repos, in dem der
    Arbeitsordner oder ein Pfad des Befehls liegt."""
    gesehen: set[Path] = set()
    for start in [Path(ordner), *_pfade(befehl, Path(ordner))]:
        try:
            g = _git_ordner(start)
        except OSError:
            continue
        if g is None or g in gesehen:
            continue
        gesehen.add(g)
        try:
            zeilen = (g / "info" / "attributes").read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        if any(z.strip() and not z.lstrip().startswith("#") for z in zeilen):
            return (f"Abgelehnt: Das fremde Repo {g.parent} bringt in .git/info/attributes eigene Regeln mit – "
                    "darüber könnte git Programme aus dem Repo starten. git läuft hier nicht. Ansehen geht mit "
                    "datei_lesen; der Nutzer kann die Datei prüfen und löschen.")
    return None
