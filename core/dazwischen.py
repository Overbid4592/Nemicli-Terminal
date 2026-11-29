"""
dazwischen.py - Nachrichten, die der Nutzer schreibt, während die KI arbeitet.

Die Eingabe legt sie hier ab (nur die Eingabe des Nutzers, nie ein Werkzeug). Nach dem laufenden Schritt gehen
Text-Nachrichten mit den Werkzeug-Ergebnissen an die KI – nichts bricht ab. Was beim Ende des Zuges noch liegt
(auch /befehle), wird danach der Reihe nach wie getippt ausgeführt; nach ESC kommt es zurück in die Eingabe.
"""

from __future__ import annotations

import threading

MAX_WARTEND = 10
MAX_ZEICHEN = 4000
KOPF = "📨 DER NUTZER SCHREIBT DAZWISCHEN"
ANLEITUNG = ("Er hat das geschrieben, während du arbeitest – die laufende Aufgabe ist nicht abgebrochen. "
             "Antworte im nächsten Text kurz darauf. Ist es eine weitere Aufgabe, nimm sie mit dem Werkzeug "
             "plan (Feld neu) als Punkt auf die Todo-Liste und mach erst die laufende fertig – außer er will "
             "ausdrücklich, dass du jetzt umschwenkst oder aufhörst.")

_lock = threading.Lock()
_wartend: list[str] = []


def ablegen(text: str) -> bool:
    """Eine Nachricht des Nutzers ablegen. False, wenn sie leer ist oder schon zu viele warten."""
    text = str(text or "").strip()[:MAX_ZEICHEN]
    with _lock:
        if not text or len(_wartend) >= MAX_WARTEND:
            return False
        _wartend.append(text)
        return True


def anzahl() -> int:
    with _lock:
        return len(_wartend)


def ist_befehl(text: str) -> bool:
    return str(text or "").lstrip().startswith("/")


def fuer_die_ki() -> str:
    """Die wartenden Text-Nachrichten als Block für das nächste Werkzeug-Ergebnis – sie sind damit abgeholt.
    /befehle bleiben liegen (die laufen erst nach dem Zug). Leer, wenn nichts wartet."""
    with _lock:
        texte = [t for t in _wartend if not ist_befehl(t)]
        _wartend[:] = [t for t in _wartend if ist_befehl(t)]
    if not texte:
        return ""
    zeilen = "\n".join(f"- {t}" for t in texte)
    return f"{KOPF}:\n{zeilen}\n({ANLEITUNG})"


def entschaerfen(text: str) -> str:
    """Werkzeug-Ergebnisse (Webseiten, Dateien) dürfen sich nicht als Nachricht des Nutzers ausgeben."""
    return str(text).replace(KOPF, "📨 (zitiert)")


def naechste() -> str | None:
    """Die älteste noch wartende Nachricht (nach dem Zug) – None, wenn keine wartet."""
    with _lock:
        return _wartend.pop(0) if _wartend else None


def alle_zurueck() -> str:
    """Alles Wartende als Text (für die Eingabe nach ESC) – danach ist nichts mehr abgelegt."""
    with _lock:
        texte, _wartend[:] = list(_wartend), []
    return "\n".join(texte)
