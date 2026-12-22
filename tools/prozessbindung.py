"""prozessbindung.py - Ein gestarteter Befehl endet spätestens mit NemiCLI.

Schließt jemand das Fenster oder stürzt NemiCLI ab, liefe ein Befehl sonst unsichtbar weiter. Unter Windows hält
ihn darum ein Job-Objekt: Schließt sich dessen letzter Handle – auch bei einem harten Ende –, beendet Windows die
Prozesse darin. Ist der Befehl von selbst fertig, wird die Bindung gelöst: Was er gestartet hat (etwa ein geöffnetes
Programm), läuft weiter.
"""

from __future__ import annotations

import os

_ENDE_MIT_HANDLE = 0x2000                 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
_ERWEITERT = 9                            # JobObjectExtendedLimitInformation

if os.name == "nt":
    import ctypes
    from ctypes import wintypes as w

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    _k32.CreateJobObjectW.restype = w.HANDLE
    _k32.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    _k32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    _k32.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
    _k32.CloseHandle.argtypes = [w.HANDLE]

    class _Grenze(ctypes.Structure):
        """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; benutzt wird nur LimitFlags."""
        _fields_ = [("zeit_prozess", ctypes.c_int64), ("zeit_job", ctypes.c_int64), ("flags", w.DWORD),
                    ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t), ("anzahl", w.DWORD),
                    ("affinitaet", ctypes.c_size_t), ("prioritaet", w.DWORD), ("planung", w.DWORD),
                    ("io", ctypes.c_ulonglong * 6), ("speicher", ctypes.c_size_t * 4)]

    def _setzen(job, flags: int) -> bool:
        g = _Grenze()
        g.flags = flags
        return bool(_k32.SetInformationJobObject(job, _ERWEITERT, ctypes.byref(g), ctypes.sizeof(g)))


def binden(p):
    """Popen-Prozess an NemiCLI binden. Gibt die Bindung für loesen() – None, wenn es nicht geht (der Befehl
    läuft dann ungebunden)."""
    if os.name != "nt":
        return None
    try:
        job = _k32.CreateJobObjectW(None, None)
        if not job:
            return None
        if _setzen(job, _ENDE_MIT_HANDLE) and _k32.AssignProcessToJobObject(job, int(p._handle)):
            return job
        _k32.CloseHandle(job)
    except (OSError, AttributeError, TypeError, ValueError):
        pass
    return None


def beenden(job) -> None:
    """Der Befehl wird abgebrochen: alle seine Prozesse auf einmal beenden, auch gerade erst gestartete."""
    if job is not None:
        _k32.TerminateJobObject(job, 1)


def loesen(job) -> None:
    """Der Befehl ist zu Ende: Prozesse, die er gestartet hat, dürfen weiterlaufen."""
    if job is None:
        return
    if _setzen(job, 0):                   # sonst bleibt der Handle offen: lieber gebunden als versehentlich beendet
        _k32.CloseHandle(job)
