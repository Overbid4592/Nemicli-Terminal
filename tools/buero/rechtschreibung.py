"""rechtschreibung.py – Rechtschreibprüfung über die Prüfung, die in Windows eingebaut ist (ISpellChecker, ab
Windows 8): keine Wörterbücher zum Herunterladen, die Sprachpakete von Windows gelten. Angesprochen über ctypes
(COM-Vtables), ohne Zusatzpaket. Ohne Windows oder ohne Sprache: verfuegbar() ist False, die Prüfung bleibt aus.

    pruefer = Pruefer("de-DE")
    pruefer.fehler("Das ist ein Tset.")      -> [(12, 4)]     (Anfang, Länge)
    pruefer.vorschlaege("Tset")              -> ["Test", …]
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import POINTER, byref, c_uint32, c_void_p, c_wchar_p

MAX_TEXT = 200_000                     # länger: abschnittsweise prüfen
MAX_VORSCHLAEGE = 8
_SPRACHEN = ("de-DE", "de-AT", "de-CH", "en-US", "en-GB")


class _GUID(ctypes.Structure):
    _fields_ = [("a", c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def aus(cls, text: str) -> "_GUID":
        g = cls()
        ctypes.oledll.ole32.CLSIDFromString(c_wchar_p(text), byref(g))
        return g


CLSID_FABRIK = "{7AB36653-1796-484B-BDFA-E74F1DB7C1DC}"
IID_FABRIK = "{8E018A9D-2415-4677-BF08-794EA61F94BB}"
_CLSCTX_INPROC = 1
_S_OK, _S_FALSE = 0, 1


def _methode(obj: c_void_p, nr: int, *argtypen):
    """Methode Nummer `nr` der Vtable eines COM-Zeigers als aufrufbare Funktion (HRESULT)."""
    vtable = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *argtypen)(vtable[nr])


def _speicher_frei(zeiger: c_void_p) -> None:
    """CoTaskMemFree gibt nichts zurück – nicht über oledll (das wertete den Rückgabewert als HRESULT)."""
    frei = ctypes.windll.ole32.CoTaskMemFree
    frei.argtypes, frei.restype = [c_void_p], None
    frei(zeiger)


def _freigeben(obj: c_void_p) -> None:
    if obj:
        _methode(obj, 2)(obj)                          # IUnknown::Release


class Pruefer:
    """Ein Prüfer je Sprache; alle Aufrufe aus einem Faden (COM-Wohnung des Fadens, der ihn anlegt)."""

    def __init__(self, sprache: str = "de-DE"):
        self.sprache = ""
        self._pruefer = c_void_p()
        self._sperre = threading.Lock()
        if sys.platform != "win32":
            return
        try:
            ctypes.oledll.ole32.CoInitializeEx(None, 2)        # STA; schon initialisiert: S_FALSE/Fehler egal
        except OSError:
            pass
        fabrik = c_void_p()
        try:
            ctypes.oledll.ole32.CoCreateInstance(byref(_GUID.aus(CLSID_FABRIK)), None, _CLSCTX_INPROC,
                                                 byref(_GUID.aus(IID_FABRIK)), byref(fabrik))
        except OSError:
            return
        try:
            for tag in (sprache, *_SPRACHEN):
                unterstuetzt = ctypes.c_int(0)
                if _methode(fabrik, 4, c_wchar_p, POINTER(ctypes.c_int))(fabrik, tag, byref(unterstuetzt)) == _S_OK \
                        and unterstuetzt.value:
                    if _methode(fabrik, 5, c_wchar_p, POINTER(c_void_p))(fabrik, tag, byref(self._pruefer)) == _S_OK:
                        self.sprache = tag
                        break
        finally:
            _freigeben(fabrik)

    def verfuegbar(self) -> bool:
        return bool(self._pruefer)

    def fehler(self, text: str) -> list[tuple[int, int]]:
        """(Anfang, Länge) jedes falsch geschriebenen Worts in `text` (Zeichen-Positionen)."""
        if not self._pruefer or not text:
            return []
        raus: list[tuple[int, int]] = []
        with self._sperre:
            liste = c_void_p()
            if _methode(self._pruefer, 4, c_wchar_p, POINTER(c_void_p))(self._pruefer, text[:MAX_TEXT],
                                                                         byref(liste)) != _S_OK:
                return []
            try:
                weiter = _methode(liste, 3, POINTER(c_void_p))
                while len(raus) < 5000:
                    einzel = c_void_p()
                    if weiter(liste, byref(einzel)) != _S_OK or not einzel:
                        break
                    try:
                        anfang, laenge, aktion = c_uint32(), c_uint32(), ctypes.c_int()
                        _methode(einzel, 3, POINTER(c_uint32))(einzel, byref(anfang))
                        _methode(einzel, 4, POINTER(c_uint32))(einzel, byref(laenge))
                        _methode(einzel, 5, POINTER(ctypes.c_int))(einzel, byref(aktion))
                        if aktion.value != 0:                    # 0 = CORRECTIVE_ACTION_NONE
                            raus.append((int(anfang.value), int(laenge.value)))
                    finally:
                        _freigeben(einzel)
            finally:
                _freigeben(liste)
        return raus

    def vorschlaege(self, wort: str) -> list[str]:
        if not self._pruefer or not wort.strip():
            return []
        raus: list[str] = []
        with self._sperre:
            liste = c_void_p()
            if _methode(self._pruefer, 5, c_wchar_p, POINTER(c_void_p))(self._pruefer, wort[:100],
                                                                         byref(liste)) != _S_OK:
                return []
            try:
                weiter = _methode(liste, 3, c_uint32, POINTER(c_void_p), POINTER(c_uint32))
                while len(raus) < MAX_VORSCHLAEGE:
                    zeiger, geholt = c_void_p(), c_uint32()
                    if weiter(liste, 1, byref(zeiger), byref(geholt)) != _S_OK or not geholt.value:
                        break
                    raus.append(ctypes.wstring_at(zeiger.value))
                    _speicher_frei(zeiger)
            finally:
                _freigeben(liste)
        return raus

    def lernen(self, wort: str) -> None:
        """Wort ins Benutzerwörterbuch von Windows (gilt dann überall)."""
        if self._pruefer and wort.strip():
            with self._sperre:
                _methode(self._pruefer, 6, c_wchar_p)(self._pruefer, wort.strip()[:100])

    def ignorieren(self, wort: str) -> None:
        """Wort für diese Sitzung nicht mehr anstreichen."""
        if self._pruefer and wort.strip():
            with self._sperre:
                _methode(self._pruefer, 7, c_wchar_p)(self._pruefer, wort.strip()[:100])

    def __del__(self):
        try:
            _freigeben(self._pruefer)
        except Exception:
            pass
