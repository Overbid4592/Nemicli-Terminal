"""shelllink.py – Windows-Verknüpfungen (.lnk) schreiben, ohne Zusatzpakete (IShellLinkW über ctypes).

Genutzt vom Setup (installer/aufspielen.py) und für die Office-Verknüpfung (tools/officelink.py). Lesen kann sie
wache/verknuepfung.py.
"""
from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes
from pathlib import Path


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def von(cls, text: str) -> "_GUID":
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


_CLSID_SHELLLINK = "{00021401-0000-0000-C000-000000000046}"
_IID_ISHELLLINKW = "{000214F9-0000-0000-C000-000000000046}"
_IID_IPERSISTFILE = "{0000010B-0000-0000-C000-000000000046}"
_FOLDERID_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


def _methode(obj: ctypes.c_void_p, index: int, *argtypes):
    """Methode `index` aus der Tabelle eines COM-Objekts (HRESULT-Fehler werden zu OSError)."""
    tabelle = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(tabelle[index])


def desktop() -> Path:
    """Der Desktop-Ordner des Benutzers, auch wenn er verschoben ist (OneDrive)."""
    pfad = ctypes.c_wchar_p()
    ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(_GUID.von(_FOLDERID_DESKTOP)), 0, None,
                                               ctypes.byref(pfad))
    try:
        if not pfad.value:
            raise OSError("Desktop-Ordner nicht gefunden")
        return Path(pfad.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(pfad)


def schreiben(datei: Path, exe: Path, argumente: str = "", beschreibung: str = "", symbol: Path | None = None,
              ordner: Path | None = None) -> Path:
    """Verknüpfung `datei` auf `exe`; ohne Angabe Arbeitsordner und Symbol von der exe."""
    ole32 = ctypes.windll.ole32
    angemeldet = ole32.CoInitialize(None) >= 0          # S_FALSE: schon angemeldet, zählt mit
    link, datei_obj = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(ctypes.byref(_GUID.von(_CLSID_SHELLLINK)), None, 1,
                               ctypes.byref(_GUID.von(_IID_ISHELLLINKW)), ctypes.byref(link))
        if not link:
            raise OSError("Verknüpfung: Shell-Objekt nicht verfügbar")
        _methode(link, 20, wintypes.LPCWSTR)(link, str(exe))                          # SetPath
        _methode(link, 9, wintypes.LPCWSTR)(link, str(ordner or exe.parent))          # SetWorkingDirectory
        _methode(link, 7, wintypes.LPCWSTR)(link, beschreibung)                       # SetDescription
        if argumente:
            _methode(link, 11, wintypes.LPCWSTR)(link, argumente)                     # SetArguments
        _methode(link, 17, wintypes.LPCWSTR, ctypes.c_int)(link, str(symbol or exe), 0)   # SetIconLocation
        _methode(link, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            link, ctypes.byref(_GUID.von(_IID_IPERSISTFILE)), ctypes.byref(datei_obj))
        _methode(datei_obj, 6, wintypes.LPCWSTR, wintypes.BOOL)(datei_obj, str(datei), True)   # Save
    finally:
        for obj in (datei_obj, link):
            if obj:
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
                    ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(obj)  # Release
        if angemeldet:
            ole32.CoUninitialize()
    return datei
