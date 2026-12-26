"""fehlertext.py – Fehler für Menschen: ein deutscher Satz, dahinter in Klammern das Original.

Eigene Meldungen von NemiCLI sind schon verständlich und gehen unverändert durch. Übersetzt werden nur die rohen
Fehler von Windows, Netz, Anbietern und Bibliotheken. Bibliotheken werden am Klassennamen erkannt, damit dieses
Modul nichts laden muss.
"""
from __future__ import annotations

import errno
import json
import re
import sqlite3
import subprocess

ORIGINAL_MAX = 160
INTERN = "Da ist in NemiCLI selbst etwas schiefgegangen – bitte noch einmal versuchen"

_WINDOWS = {
    5: "Zugriff verweigert – die Datei ist geschützt oder gerade in Benutzung",
    32: "Die Datei ist gerade in einem anderen Programm offen – dort schließen und noch einmal versuchen",
    33: "Die Datei ist gerade in einem anderen Programm offen – dort schließen und noch einmal versuchen",
    21: "Das Laufwerk ist nicht bereit",
    53: "Der Netzwerkpfad ist nicht erreichbar",
    112: "Auf dem Laufwerk ist kein Platz mehr",
    206: "Der Pfad ist zu lang",
    1455: "Der Arbeitsspeicher reicht nicht – andere Programme schließen und noch einmal versuchen",
}
_ERRNO = {
    errno.ENOENT: "Datei oder Ordner nicht gefunden",
    errno.EACCES: _WINDOWS[5],
    errno.EPERM: _WINDOWS[5],
    errno.EEXIST: "Das gibt es dort schon",
    errno.ENOSPC: _WINDOWS[112],
    errno.EISDIR: "Das ist ein Ordner, keine Datei",
    errno.ENOTDIR: "Das ist kein Ordner",
    errno.ENOTEMPTY: "Der Ordner ist nicht leer",
    errno.ECONNREFUSED: "Die Gegenstelle nimmt keine Verbindung an – läuft das Programm?",
    errno.ECONNRESET: "Die Verbindung wurde unterbrochen",
    errno.EADDRINUSE: "Der Anschluss (Port) ist schon belegt",
}
_STATUS = {
    400: "Der Anbieter lehnt die Anfrage ab",
    401: "Der API-Schlüssel wird nicht angenommen – unter /model prüfen",
    402: "Das Guthaben beim Anbieter ist aufgebraucht",
    403: "Der Anbieter erlaubt diesen Zugriff nicht",
    404: "Das gibt es dort nicht (mehr) – bei einem Modell unter /model ein anderes wählen",
    408: "Der Anbieter hat zu lange gebraucht – noch einmal versuchen",
    413: "Die Anfrage ist zu groß",
    429: "Zu viele Anfragen oder Kontingent erreicht – kurz warten und noch einmal versuchen",
}
_NETZ_ZEIT = "Die Gegenstelle hat zu lange nicht geantwortet – noch einmal versuchen"
_NETZ_WEG = "Keine Verbindung – Internet und Anbieter prüfen"
_KLASSEN = {
    "ConnectTimeout": _NETZ_ZEIT, "ReadTimeout": _NETZ_ZEIT, "WriteTimeout": _NETZ_ZEIT, "PoolTimeout": _NETZ_ZEIT,
    "APITimeoutError": _NETZ_ZEIT, "ConnectError": _NETZ_WEG, "APIConnectionError": _NETZ_WEG,
    "ReadError": "Die Verbindung wurde unterbrochen – noch einmal versuchen",
    "RemoteProtocolError": "Die Verbindung wurde unterbrochen – noch einmal versuchen",
    "OutOfMemoryError": "Der Speicher der Grafikkarte reicht nicht – kleinere Größe wählen oder ein Modell entladen",
    "UnidentifiedImageError": "Das ist kein Bild, das sich öffnen lässt",
    "BadZipFile": "Die Datei ist beschädigt oder kein ZIP-Archiv",
}
_INTERNE = (AttributeError, NameError, KeyError, IndexError, TypeError, AssertionError, RecursionError,
            NotImplementedError)
_SCHLUESSEL = re.compile(r"\b(?:sk|pk|key|hf|gsk|xai|AIza)[-_]?[A-Za-z0-9_*\-]{12,}")


def _status(e: BaseException) -> int:
    wert = getattr(e, "status_code", None) or getattr(getattr(e, "response", None), "status_code", None)
    return wert if isinstance(wert, int) else 0


def _satz(e: BaseException) -> str:
    if (code := _status(e)):
        return _STATUS.get(code) or ("Der Anbieter hat gerade eine Störung – später noch einmal versuchen"
                                     if code >= 500 else "")
    for klasse in type(e).__mro__:
        if klasse.__name__ in _KLASSEN:
            return _KLASSEN[klasse.__name__]
    if isinstance(e, subprocess.TimeoutExpired):
        return "Das Programm hat zu lange gebraucht und wurde beendet"
    if isinstance(e, subprocess.CalledProcessError):
        return "Das Programm hat einen Fehler gemeldet"
    if isinstance(e, OSError):
        return (_WINDOWS.get(getattr(e, "winerror", None) or 0) or _ERRNO.get(e.errno or 0)
                or (_NETZ_ZEIT if isinstance(e, TimeoutError) and not str(e) else ""))
    if isinstance(e, MemoryError):
        return _WINDOWS[1455]
    if isinstance(e, json.JSONDecodeError):
        return "Die Daten sind beschädigt oder unvollständig"
    if isinstance(e, UnicodeError):
        return "Der Text hat eine unbekannte Kodierung"
    if isinstance(e, sqlite3.OperationalError) and "locked" in str(e):
        return "Die Datenbank ist gerade in Benutzung – gleich noch einmal versuchen"
    if isinstance(e, sqlite3.DatabaseError) and re.search(r"malformed|not a database", str(e)):
        return "Die Datenbank ist beschädigt"
    if isinstance(e, ModuleNotFoundError):
        return "Ein Baustein fehlt – /einrichten richtet die Arbeits-Umgebung ein"
    return INTERN if isinstance(e, _INTERNE) else ""


def _original(e: BaseException) -> str:
    text = _SCHLUESSEL.sub("***", " ".join(str(e).split()))
    if isinstance(e, (OSError, *_INTERNE)) or not text:       # „'name'“ allein sagt nichts
        text = f"{type(e).__name__}: {text}".rstrip(": ")
    return text if len(text) <= ORIGINAL_MAX else text[:ORIGINAL_MAX - 1] + "…"


def klar(e) -> str:
    """Text für den Nutzer. Eigene Meldungen unverändert, rohe Fehler als „Satz (Original)“."""
    if not isinstance(e, BaseException):
        return str(e)
    if (satz := _satz(e)):
        return f"{satz} ({_original(e)})"
    return str(e) or _original(e)
