"""Herkunft: Wo kommt eine ausführbare Datei her – Ort, Signatur, Tarnung?

Ein Prozessname ist das Einzige an einem Prozess, das frei wählbar ist. Ein
Urteil, das sich auf den Namen stützt („heißt wie ein Windows-Programm, also
ist es eins“), ist deshalb wertlos: dieselbe Datei unter %TEMP% erzeugt ein
identisches Ereignis. Belegbar sind nur Pfad und Signatur, und beide müssen im
Alarm stehen, bevor jemand danach fragt – eine Prüfung, die erst auf Zuruf
passiert, unterbleibt irgendwann.

Zwei Kosten-Klassen, deshalb zwei Wege:

* `maskerade()` und `ist_systemort()` kosten nichts – reine Pfadprüfung. Die
  laufen bei jedem Prozessstart über die Regel R014.
* `signatur()` prüft Authenticode und läuft nur, wenn ein Alarm tatsächlich
  vorgelegt wird. Das Ergebnis wird über (Pfad, Änderungszeit, Größe) gecacht –
  ändert sich die Datei, wird neu geprüft.

Signatur und Ereignisprotokolle werden im eigenen Prozess über die Windows-
Bibliotheken gelesen (wintrust.dll, wevtapi.dll) – ohne Hilfsprozesse.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

_WINDOWS = os.environ.get("SystemRoot") or r"C:\Windows"
_PROGRAMME = os.environ.get("ProgramFiles") or r"C:\Program Files"
_PROGRAMME_X86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"

# Orte, an denen nur mit Administrator- oder Systemrechten geschrieben werden kann.
# Ein Systemprogramm, das hier liegt, ist an der richtigen Stelle.
SYSTEM_ORTE = tuple(os.path.normcase(p) for p in (
    os.path.join(_WINDOWS, "System32"),
    os.path.join(_WINDOWS, "SysWOW64"),
    os.path.join(_WINDOWS, "SystemApps"),
    os.path.join(_WINDOWS, "WinSxS"),
    os.path.join(_WINDOWS, "servicing"),
    os.path.join(_WINDOWS, "UUS"),
    os.path.join(_WINDOWS, "ImmersiveControlPanel"),
    os.path.join(_PROGRAMME, "WindowsApps"),
))

# … mit Ausnahme der Ablageorte INNERHALB des Windows-Ordners: dort packen auch
# Installer aus (z. B. `C:\Windows\SystemTemp\…`). Solche Ordner sind kein
# Beleg für Herkunft und zählen hier bewusst nicht als geschützt.
# Dazu die bekannten Unterordner von System32/SysWOW64, in die auch normale Nutzer schreiben dürfen.
KEINE_SYSTEM_ORTE = tuple(os.path.normcase(p) for p in (
    os.path.join(_WINDOWS, "Temp"),
    os.path.join(_WINDOWS, "SystemTemp"),
    os.path.join(_WINDOWS, "Tasks"),
    os.path.join(_WINDOWS, "Debug"),
    os.path.join(_WINDOWS, "Tracing"),
    os.path.join(_WINDOWS, "Registration", "CRMLog"),
    *(os.path.join(_WINDOWS, sys_, *teil) for sys_ in ("System32", "SysWOW64") for teil in (
        ("Tasks",), ("Tasks_Migrated",), ("Com", "dmp"), ("FxsTmp",), ("spool", "PRINTERS"),
        ("spool", "SERVERS"), ("spool", "drivers", "color"), ("Microsoft", "Crypto", "RSA", "MachineKeys"),
        ("LogFiles", "WMI"),
    )),
))

# Systemprogramme, die direkt im Windows-Ordner liegen statt in System32. Erlaubt
# ist nur genau diese Datei – nicht der Windows-Ordner als Ganzes, in dem auch
# Installer auspacken.
SYSTEM_EINZELDATEIEN = frozenset(os.path.normcase(os.path.join(_WINDOWS, n)) for n in (
    "explorer.exe",
))

# Namen, die nur aus einem Systemordner kommen dürfen. `updater.exe`,
# `python.exe` & Co. gehören NICHT hierher – die liegen legitim überall.
SYSTEM_BINAERE = frozenset((
    "svchost.exe", "lsass.exe", "services.exe", "csrss.exe", "smss.exe", "wininit.exe",
    "winlogon.exe", "spoolsv.exe", "explorer.exe", "taskhostw.exe", "dllhost.exe",
    "rundll32.exe", "regsvr32.exe", "conhost.exe", "sihost.exe", "ctfmon.exe",
    "runtimebroker.exe", "searchindexer.exe", "searchprotocolhost.exe", "wuauclt.exe",
    "msiexec.exe", "wmiprvse.exe", "audiodg.exe", "fontdrvhost.exe", "dwm.exe",
    "textinputhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
    "backgroundtaskhost.exe", "smartscreen.exe", "sppsvc.exe", "wermgr.exe",
    "consent.exe", "dashost.exe", "lsm.exe", "userinit.exe",
))


def ist_systemort(exe: str) -> bool:
    """Liegt die Datei an einem Ort, an den nur System/Administrator schreiben darf?"""
    if not exe:
        return False
    p = os.path.normcase(os.path.abspath(exe))
    if any(p.startswith(x + os.sep) for x in KEINE_SYSTEM_ORTE):
        return False
    return any(p.startswith(x + os.sep) for x in SYSTEM_ORTE)


def maskerade(prozess: str, exe: str) -> str:
    """Trägt ein Programm den Namen eines Systemprogramms, liegt aber woanders?

    Gibt den Grund als Satz zurück, sonst "". Kostet nichts – nur Pfadvergleich.
    Leerer Pfad heißt „nicht lesbar“ (ohne Adminrechte häufig) und nie „verdächtig“:
    lieber nichts sagen als falsch anschlagen.
    """
    name = (prozess or "").strip().lower()
    if not name or not exe or name not in SYSTEM_BINAERE:
        return ""
    if ist_systemort(exe):
        return ""
    pfad = os.path.normcase(os.path.abspath(exe))
    if pfad in SYSTEM_EINZELDATEIEN and os.path.basename(pfad) == name:
        return ""
    return (f"{prozess} ist ein Windows-Systemprogramm, läuft hier aber aus {exe}. "
            "Systemprogramme kommen ausschließlich aus System32, SysWOW64, SystemApps "
            "oder WinSxS – derselbe Name an einem anderen Ort ist ein Tarnmuster.")


# ---------------------------------------------------------------------------
# Umbenannte Systemprogramme (version.dll: OriginalFilename aus den Versionsdaten)
# ---------------------------------------------------------------------------

# Werkzeuge, die Angreifer gern umbenannt mitbringen (ATT&CK T1036.003). Vorbild: Velociraptor
# Windows.Detection.BinaryRename. Nur diese – ein anderes Programm mit eigenem Originalnamen ist normal.
UMBENENNBAR = {"cmd.exe", "powershell.exe", "pwsh.exe", "rundll32.exe", "regsvr32.exe", "mshta.exe",
               "wscript.exe", "cscript.exe", "certutil.exe", "bitsadmin.exe", "schtasks.exe", "wmic.exe",
               "reg.exe", "net.exe", "net1.exe", "sc.exe", "msbuild.exe", "installutil.exe", "regasm.exe",
               "regsvcs.exe", "msiexec.exe", "cmstp.exe", "forfiles.exe", "conhost.exe"}
_ORIGINAL_MAX_BYTES = 20 * 1024 * 1024           # größere Dateien sind keine umbenannten Systemwerkzeuge
_original_cache: dict[tuple, str] = {}


def originalname(exe: str) -> str:
    """OriginalFilename aus den Versionsdaten einer Programmdatei (klein, ohne .mui) – "" wenn keiner."""
    if os.name != "nt" or not exe or im_schutzrevier(exe):
        return ""
    kennung = _kennung(exe)
    if kennung is None or kennung[2] > _ORIGINAL_MAX_BYTES:
        return ""
    with _cache_lock:
        if kennung in _original_cache:
            return _original_cache[kennung]
    name = ""
    try:
        import ctypes
        from ctypes import wintypes as w
        v = ctypes.WinDLL("version", use_last_error=True)
        groesse = v.GetFileVersionInfoSizeW(exe, None)
        if groesse:
            puffer = ctypes.create_string_buffer(groesse)
            if v.GetFileVersionInfoW(exe, 0, groesse, puffer):
                zeiger, laenge = ctypes.c_void_p(), w.UINT()
                sprachen = []
                if v.VerQueryValueW(puffer, r"\VarFileInfo\Translation", ctypes.byref(zeiger),
                                    ctypes.byref(laenge)) and laenge.value >= 4:
                    paare = (w.WORD * (laenge.value // 2)).from_address(zeiger.value)
                    sprachen = [f"{paare[i]:04x}{paare[i + 1]:04x}" for i in range(0, len(paare) - 1, 2)]
                for sp in sprachen + ["040904b0", "040904e4", "000004b0"]:
                    if v.VerQueryValueW(puffer, rf"\StringFileInfo\{sp}\OriginalFilename",
                                        ctypes.byref(zeiger), ctypes.byref(laenge)) and laenge.value:
                        name = ctypes.wstring_at(zeiger.value, laenge.value).rstrip("\0").strip().lower()
                        break
    except Exception:
        name = ""
    if name.endswith(".mui"):
        name = name[:-4]
    with _cache_lock:
        if len(_original_cache) > _CACHE_GRENZE:
            _original_cache.clear()
        _original_cache[kennung] = name
    return name


def umbenannt(prozess: str, exe: str) -> str:
    """Ein bekanntes Systemwerkzeug unter anderem Namen? Satz mit Grund, sonst ""."""
    if not exe:
        return ""
    original = originalname(exe)
    if original not in UMBENENNBAR:
        return ""
    jetzt = os.path.basename(exe).lower()
    if jetzt == original:
        return ""
    return (f"{os.path.basename(exe)} ist laut seinen Versionsdaten eigentlich {original} – ein "
            "Windows-Werkzeug unter fremdem Namen. So tarnen Angreifer mitgebrachte Werkzeuge "
            f"(läuft aus {exe}).")


# ---------------------------------------------------------------------------
# Signatur (wintrust.dll)
# ---------------------------------------------------------------------------

_cache: dict[tuple, dict] = {}
_cache_lock = threading.Lock()
_CACHE_GRENZE = 400

# WinVerifyTrust-Ergebnis -> die bisherigen Statusnamen (Valid, NotSigned …)
_STATUS = {
    0x00000000: "Valid",
    0x800B0100: "NotSigned",                 # TRUST_E_NOSIGNATURE
    0x80096010: "HashMismatch",              # TRUST_E_BAD_DIGEST
    0x800B0003: "NotSupportedFileFormat",    # TRUST_E_SUBJECT_FORM_UNKNOWN
    0x800B0004: "NotTrusted",                # TRUST_E_SUBJECT_NOT_TRUSTED
    0x800B0109: "UntrustedRoot",             # CERT_E_UNTRUSTEDROOT: Wurzel unbekannt, z. B. selbst erstellt
    0x800B010A: "NotTrusted",                # CERT_E_CHAINING
    0x800B0111: "NotTrusted",                # TRUST_E_EXPLICIT_DISTRUST
    0x800B0101: "NotTrusted",                # CERT_E_EXPIRED
    0x800B010C: "NotTrusted",                # CERT_E_REVOKED
}
_KEINE_SIGNATUR = (0x800B0100, 0x800B0003)   # dann im Windows-Katalog nachsehen


def _kennung(pfad: str) -> tuple | None:
    """(Pfad, Änderungszeit, Größe) – tauscht jemand die Datei aus, prüfen wir neu."""
    try:
        s = os.stat(pfad)
    except OSError:
        return None
    return (os.path.normcase(os.path.abspath(pfad)), int(s.st_mtime), s.st_size)


# Ordner der Schutzsoftware durchsucht die Wache nicht (Vollscan, Wächter-Scan). Signatur und SHA-256 einer
# einzelnen Datei daraus liest sie: ohne sie bliebe jeder Alarm zum Virenschutz unbelegt.
# Die Liste kommt aus dem Windows-Sicherheitscenter; der eingebaute Virenschutz steht dort oft nicht und
# wird über die Dienstverwaltung gefunden (_schutz_dienste).
_SCHUTZ_TTL = 600.0
_schutz: dict = {"t": -1e9, "ordner": []}
_LAUNCH_ANTIMALWARE = 3                      # SERVICE_LAUNCH_PROTECTED_ANTIMALWARE_LIGHT
_FILTER_GRUPPE = "fsfilter anti-virus"
_ALLGEMEIN = {"microsoft", "common files", "windowsapps", "windows nt"}   # zu grob für einen Produktordner


def _dienst_pfade() -> list[str]:
    """Programmpfade geschützter Antimalware-Dienste und der Virenschutz-Dateisystemfilter."""
    try:
        import winreg
    except ImportError:
        return []
    pfade = []
    try:
        dienste = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services")
    except OSError:
        return []
    with dienste:
        i = 0
        while True:
            try:
                name = winreg.EnumKey(dienste, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(dienste, name) as d:
                    def wert(feld):
                        try:
                            return winreg.QueryValueEx(d, feld)[0]
                        except OSError:
                            return None
                    if wert("LaunchProtected") == _LAUNCH_ANTIMALWARE or \
                            str(wert("Group") or "").lower() == _FILTER_GRUPPE:
                        pfade.append(str(wert("ImagePath") or ""))
            except OSError:
                continue
    return pfade


def _schutz_dienste() -> list[str]:
    """Produktordner aus `_dienst_pfade` samt gleichnamiger Ordner (und „<Name> …“) unter Programme
    und ProgramData. Treiber zählen nur mit eigenem Unterordner von drivers."""
    win = os.path.normcase(_WINDOWS)
    daten = os.environ.get("ProgramData") or r"C:\ProgramData"
    basen = [b for b in (_PROGRAMME, _PROGRAMME_X86, daten, os.path.join(daten, "Microsoft")) if b]
    namen, raus = set(), set()
    for roh in _dienst_pfade():
        roh = os.path.expandvars(roh.strip())
        exe = roh[1:].split('"', 1)[0] if roh.startswith('"') else roh.split(" ", 1)[0]
        low = exe.lower()
        if low.startswith("\\systemroot\\"):
            exe = _WINDOWS + exe[len("\\systemroot"):]
        elif low.startswith("system32\\"):
            exe = os.path.join(_WINDOWS, exe)
        verz = os.path.normcase(os.path.dirname(exe))
        treiber = os.path.join(win, "system32", "drivers")
        if verz.startswith(treiber + os.sep):
            raus.add(verz)
            continue
        for b in sorted(basen, key=len, reverse=True):
            nb = os.path.normcase(b)
            if verz.startswith(nb + os.sep):
                name = verz[len(nb) + 1:].split(os.sep)[0]
                if name and name not in _ALLGEMEIN:
                    namen.add(name)
                break
    for b in basen:
        try:
            eintraege = os.listdir(b)
        except OSError:
            continue
        for e in eintraege:
            el = e.lower()
            if any(el == n or el.startswith(n + " ") for n in namen):
                raus.add(os.path.join(b, e))
    return sorted(raus)


def schutz_ordner() -> list[str]:
    """Programmordner der Schutzsoftware (normcase), kurz gemerkt."""
    jetzt = time.monotonic()
    if jetzt - _schutz["t"] < _SCHUTZ_TTL:
        return _schutz["ordner"]
    try:
        from .vollscan import ausgelassene_ordner
        ordner = list(ausgelassene_ordner())
    except Exception:
        ordner = []
    try:
        ordner += _schutz_dienste()
    except Exception:
        pass
    _schutz.update(t=jetzt, ordner=sorted({os.path.normcase(os.path.abspath(o)) for o in ordner}))
    return _schutz["ordner"]


def _im_ordner(n: str, ordner: list[str]) -> bool:
    return any(n == o or n.startswith(o + os.sep) for o in ordner)


def _lang_bis_schutz(n: str, ordner: list[str]) -> str:
    """8.3-Kurznamen Teil für Teil auflösen. Hält an, sobald der Pfad ein Schutz-Ordner ist: nachgeschlagen wird
    nur im jeweils übergeordneten Ordner, nie darin."""
    try:
        import ctypes
        lang = ctypes.WinDLL("kernel32", use_last_error=True).GetLongPathNameW
        lang.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        lang.restype = ctypes.c_uint32
    except (OSError, AttributeError):
        return n
    laufwerk, rest = os.path.splitdrive(n)
    weg = laufwerk + os.sep
    for teil in (t for t in rest.split(os.sep) if t):
        kandidat = os.path.join(weg, teil)
        if "~" in teil:
            puffer = ctypes.create_unicode_buffer(1024)
            if 0 < lang(kandidat, puffer, 1024) < 1024:
                kandidat = puffer.value
        weg = os.path.normcase(kandidat)
        if _im_ordner(weg, ordner):
            break
    return weg


def im_schutzrevier(pfad: str) -> bool:
    if not pfad or os.name != "nt":
        return False
    try:
        n = os.path.normcase(os.path.abspath(str(pfad).strip('"')))
    except (ValueError, OSError):
        return False
    ordner = schutz_ordner()
    if _im_ordner(n, ordner):
        return True
    return "~" in n and _im_ordner(_lang_bis_schutz(n, ordner), ordner)


def signatur(exe: str, timeout: float = 12.0) -> dict:
    """Authenticode-Signatur einer Datei: {status, signierer, gueltig, gecacht}; bei einer lesbaren Signatur dazu
    `abdruck` (SHA-256 des Zertifikats).

    status: Valid, NotSigned, HashMismatch, NotTrusted, UntrustedRoot, NotSupportedFileFormat,
    UnknownError. UntrustedRoot (Signatur intakt, Wurzel unbekannt) zählt wie unsigniert – selbst
    erstellen kann so ein Zertifikat jeder; NotTrusted (gesperrt, abgelaufen, misstraut) bleibt rot. `fehlt` heißt: Datei nicht (mehr) da, `unbekannt`: nicht
    prüfbar (kein Windows, Bibliothek nicht ladbar).
    """
    if not exe:
        return {"status": "unbekannt", "signierer": "", "gueltig": False, "gecacht": False}
    kennung = _kennung(exe)
    if kennung is None:
        return {"status": "fehlt", "signierer": "", "gueltig": False, "gecacht": False}
    with _cache_lock:
        treffer = _cache.get(kennung)
    if treffer is not None:
        return dict(treffer, gecacht=True)

    ergebnis = _pruefen(exe, timeout)
    with _cache_lock:
        if len(_cache) > _CACHE_GRENZE:
            _cache.clear()
        _cache[kennung] = ergebnis
    return dict(ergebnis, gecacht=False)


_WT: dict = {}


def _wintrust():
    """ctypes-Anbindung an wintrust.dll/crypt32.dll – einmal aufgebaut, dann gemerkt."""
    if _WT:
        return _WT
    import ctypes
    from ctypes import wintypes as w

    class GUID(ctypes.Structure):
        _fields_ = [("d1", w.DWORD), ("d2", w.WORD), ("d3", w.WORD), ("d4", ctypes.c_ubyte * 8)]

    class DateiInfo(ctypes.Structure):          # WINTRUST_FILE_INFO
        _fields_ = [("cbStruct", w.DWORD), ("pcwszFilePath", w.LPCWSTR),
                    ("hFile", w.HANDLE), ("pgKnownSubject", ctypes.c_void_p)]

    class KatalogInfo(ctypes.Structure):        # WINTRUST_CATALOG_INFO
        _fields_ = [("cbStruct", w.DWORD), ("dwCatalogVersion", w.DWORD),
                    ("pcwszCatalogFilePath", w.LPCWSTR), ("pcwszMemberTag", w.LPCWSTR),
                    ("pcwszMemberFilePath", w.LPCWSTR), ("hMemberFile", w.HANDLE),
                    ("pbCalculatedFileHash", ctypes.c_void_p), ("cbCalculatedFileHash", w.DWORD),
                    ("pcCatalogContext", ctypes.c_void_p), ("hCatAdmin", w.HANDLE)]

    class TrustDaten(ctypes.Structure):         # WINTRUST_DATA
        _fields_ = [("cbStruct", w.DWORD), ("pPolicyCallbackData", ctypes.c_void_p),
                    ("pSIPClientData", ctypes.c_void_p), ("dwUIChoice", w.DWORD),
                    ("fdwRevocationChecks", w.DWORD), ("dwUnionChoice", w.DWORD),
                    ("pInfo", ctypes.c_void_p), ("dwStateAction", w.DWORD),
                    ("hWVTStateData", w.HANDLE), ("pwszURLReference", w.LPWSTR),
                    ("dwProvFlags", w.DWORD), ("dwUIContext", w.DWORD),
                    ("pSignatureSettings", ctypes.c_void_p)]

    class KatalogDatei(ctypes.Structure):       # CATALOG_INFO
        _fields_ = [("cbStruct", w.DWORD), ("wszCatalogFile", w.WCHAR * 260)]

    wt = ctypes.WinDLL("wintrust")
    c32 = ctypes.WinDLL("crypt32")
    wt.WinVerifyTrust.restype = w.LONG
    wt.WinVerifyTrust.argtypes = [w.HWND, ctypes.POINTER(GUID), ctypes.c_void_p]
    wt.WTHelperProvDataFromStateData.restype = ctypes.c_void_p
    wt.WTHelperProvDataFromStateData.argtypes = [w.HANDLE]
    wt.WTHelperGetProvSignerFromChain.restype = ctypes.c_void_p
    wt.WTHelperGetProvSignerFromChain.argtypes = [ctypes.c_void_p, w.DWORD, w.BOOL, w.DWORD]
    wt.CryptCATAdminAcquireContext2.restype = w.BOOL
    wt.CryptCATAdminAcquireContext2.argtypes = [ctypes.POINTER(w.HANDLE), ctypes.c_void_p,
                                                w.LPCWSTR, ctypes.c_void_p, w.DWORD]
    wt.CryptCATAdminCalcHashFromFileHandle2.restype = w.BOOL
    wt.CryptCATAdminCalcHashFromFileHandle2.argtypes = [w.HANDLE, w.HANDLE, ctypes.POINTER(w.DWORD),
                                                        ctypes.c_void_p, w.DWORD]
    wt.CryptCATAdminEnumCatalogFromHash.restype = w.HANDLE
    wt.CryptCATAdminEnumCatalogFromHash.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, w.DWORD,
                                                    ctypes.c_void_p]
    wt.CryptCATCatalogInfoFromContext.restype = w.BOOL
    wt.CryptCATCatalogInfoFromContext.argtypes = [w.HANDLE, ctypes.POINTER(KatalogDatei), w.DWORD]
    wt.CryptCATAdminReleaseCatalogContext.argtypes = [w.HANDLE, w.HANDLE, w.DWORD]
    wt.CryptCATAdminReleaseContext.argtypes = [w.HANDLE, w.DWORD]
    c32.CertGetCertificateContextProperty.restype = w.BOOL
    c32.CertGetCertificateContextProperty.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_void_p,
                                                      ctypes.POINTER(w.DWORD)]
    c32.CertGetNameStringW.restype = w.DWORD
    c32.CertGetNameStringW.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p,
                                       w.LPWSTR, w.DWORD]
    aktion = GUID(0x00AAC56B, 0xCD44, 0x11D0,
                  (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
    _WT.update(ct=ctypes, w=w, wt=wt, c32=c32, aktion=aktion, DateiInfo=DateiInfo,
               KatalogInfo=KatalogInfo, TrustDaten=TrustDaten, KatalogDatei=KatalogDatei)
    return _WT


def _signierer(t: dict, zustand) -> tuple[str, str]:
    """(Anzeigename, SHA-256) des ersten Zertifikats aus dem Prüfzustand."""
    ct = t["ct"]
    daten = t["wt"].WTHelperProvDataFromStateData(zustand)
    if not daten:
        return "", ""
    sgnr = t["wt"].WTHelperGetProvSignerFromChain(daten, 0, False, 0)
    if not sgnr:
        return "", ""
    # CRYPT_PROVIDER_SGNR: DWORD cbStruct, FILETIME, DWORD csCertChain (@12), Zeiger pasCertChain (@16)
    anzahl = ct.c_uint32.from_address(sgnr + 12).value
    kette = ct.c_void_p.from_address(sgnr + 16).value
    if not anzahl or not kette:
        return "", ""
    zert = ct.c_void_p.from_address(kette + 8).value      # CRYPT_PROVIDER_CERT.pCert
    if not zert:
        return "", ""
    puffer = ct.create_unicode_buffer(256)
    t["c32"].CertGetNameStringW(zert, 4, 0, None, puffer, 256)   # CERT_NAME_SIMPLE_DISPLAY_TYPE
    summe, n = (ct.c_ubyte * 32)(), t["w"].DWORD(32)
    ok = t["c32"].CertGetCertificateContextProperty(zert, 107, summe, ct.byref(n))   # CERT_SHA256_HASH_PROP_ID
    return puffer.value.strip(), bytes(summe).hex() if ok and n.value == 32 else ""


def _vertrauen(t: dict, info, art: int) -> tuple[int, str, str]:
    """WinVerifyTrust ohne Oberfläche und ohne Netzabruf -> (Ergebnis, Signierer, Zertifikat-Fingerabdruck)."""
    ct = t["ct"]
    d = t["TrustDaten"]()
    d.cbStruct = ct.sizeof(d)
    d.dwUIChoice = 2                       # WTD_UI_NONE
    d.fdwRevocationChecks = 0              # WTD_REVOKE_NONE
    d.dwUnionChoice = art                  # 1 = Datei, 2 = Katalog
    d.pInfo = ct.cast(ct.pointer(info), ct.c_void_p)
    d.dwStateAction = 1                    # WTD_STATEACTION_VERIFY
    d.dwProvFlags = 0x10 | 0x1000          # keine Sperrlisten, nur Cache – nichts aus dem Netz
    ergebnis = t["wt"].WinVerifyTrust(None, ct.byref(t["aktion"]), ct.byref(d)) & 0xFFFFFFFF
    name = abdruck = ""
    try:
        if d.hWVTStateData:
            name, abdruck = _signierer(t, d.hWVTStateData)
    finally:
        d.dwStateAction = 2                # WTD_STATEACTION_CLOSE
        t["wt"].WinVerifyTrust(None, ct.byref(t["aktion"]), ct.byref(d))
    return ergebnis, name, abdruck


def _katalog(t: dict, pfad: str) -> tuple[int, str, str] | None:
    """Windows-Dateien sind oft nicht selbst signiert, sondern über einen Katalog."""
    import msvcrt
    ct, w, wt = t["ct"], t["w"], t["wt"]
    for algo in ("SHA256", None):          # None = SHA1-Kataloge älterer Pakete
        admin = w.HANDLE()
        if not wt.CryptCATAdminAcquireContext2(ct.byref(admin), None, algo, None, 0):
            continue
        try:
            with open(pfad, "rb") as f:
                h = w.HANDLE(msvcrt.get_osfhandle(f.fileno()))
                n = w.DWORD(0)
                wt.CryptCATAdminCalcHashFromFileHandle2(admin, h, ct.byref(n), None, 0)
                if not n.value:
                    continue
                hash_ = (ct.c_ubyte * n.value)()
                if not wt.CryptCATAdminCalcHashFromFileHandle2(admin, h, ct.byref(n), hash_, 0):
                    continue
            kat = wt.CryptCATAdminEnumCatalogFromHash(admin, hash_, n.value, 0, None)
            if not kat:
                continue
            try:
                ki = t["KatalogDatei"]()
                ki.cbStruct = ct.sizeof(ki)
                if not wt.CryptCATCatalogInfoFromContext(kat, ct.byref(ki), 0):
                    continue
                info = t["KatalogInfo"]()
                info.cbStruct = ct.sizeof(info)
                info.pcwszCatalogFilePath = ki.wszCatalogFile
                info.pcwszMemberTag = bytes(hash_).hex().upper()
                info.pcwszMemberFilePath = pfad
                info.pbCalculatedFileHash = ct.cast(hash_, ct.c_void_p)
                info.cbCalculatedFileHash = n.value
                info.hCatAdmin = admin
                return _vertrauen(t, info, 2)
            finally:
                wt.CryptCATAdminReleaseCatalogContext(admin, kat, 0)
        except OSError:
            return None
        finally:
            wt.CryptCATAdminReleaseContext(admin, 0)
    return None


def _pruefen(exe: str, timeout: float) -> dict:
    """Eingebettete Signatur prüfen, sonst den Windows-Katalog. `timeout` bleibt
    für die Aufrufform erhalten – geprüft wird lokal und ohne Netz."""
    if os.name != "nt":
        return {"status": "unbekannt", "signierer": "", "gueltig": False}
    try:
        t = _wintrust()
        info = t["DateiInfo"]()
        info.cbStruct = t["ct"].sizeof(info)
        info.pcwszFilePath = exe
        ergebnis, name, abdruck = _vertrauen(t, info, 1)
        if ergebnis in _KEINE_SIGNATUR:
            aus_katalog = _katalog(t, exe)
            if aus_katalog is not None:
                ergebnis, name, abdruck = aus_katalog
    except Exception:
        return {"status": "unbekannt", "signierer": "", "gueltig": False}
    status = _STATUS.get(ergebnis, "UnknownError")
    return {"status": status, "signierer": name, "gueltig": status == "Valid", "abdruck": abdruck}


# ---------------------------------------------------------------------------
# Stand einer Datei (SHA-256) – für „bekannt“, Dämpfung und Vollscan-Funde
# ---------------------------------------------------------------------------

HASH_MAX_BYTES = 256 * 1024 * 1024      # größere Dateien werden nicht gehasht (kein Stand, gilt als unbekannt)
_NICHT_LOKAL = 0x00001000 | 0x00040000 | 0x00400000   # Cloud-Platzhalter: Lesen löste einen Download aus
_hash_cache: dict[tuple, str] = {}


def sha256_datei(pfad: str, rechnen: bool = True) -> str:
    """SHA-256 einer Datei, zwischengespeichert je (Pfad, Änderungszeit, Größe). `rechnen=False`: nur
    aus dem Zwischenspeicher. '' wenn nicht lesbar, zu groß, Netzwerkpfad oder Cloud-Platzhalter."""
    if not pfad or str(pfad).replace("/", "\\").startswith("\\\\"):
        return ""
    kennung = _kennung(pfad)
    if kennung is None:
        return ""
    with _cache_lock:
        if kennung in _hash_cache:
            return _hash_cache[kennung]
    if not rechnen or kennung[2] > HASH_MAX_BYTES:
        return ""
    try:
        if getattr(os.stat(pfad), "st_file_attributes", 0) & _NICHT_LOKAL:
            return ""
        import hashlib
        h = hashlib.sha256()
        with open(pfad, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
    except OSError:
        return ""
    digest = h.hexdigest()
    with _cache_lock:
        if len(_hash_cache) > _CACHE_GRENZE * 5:
            _hash_cache.clear()
        _hash_cache[kennung] = digest
    return digest


def fingerabdruck(pfad: str, rechnen: bool = True) -> dict:
    """{sha256, signierer, groesse, mtime} – leer, wenn die Datei nicht lesbar ist."""
    kennung = _kennung(pfad) if pfad else None
    if kennung is None:
        return {}
    sha = sha256_datei(pfad, rechnen=rechnen)
    if not sha:
        return {}
    try:
        s = signatur(pfad) if rechnen else {}
    except Exception:
        s = {}
    return {"sha256": sha, "signierer": str(s.get("signierer") or ""), "groesse": kennung[2], "mtime": kennung[1]}


def stand_gleich(pfad: str, stand: dict, rechnen: bool = True) -> bool:
    """Ist die Datei noch im gemerkten Stand? Gleiche Größe und Änderungszeit genügen (wie beim Signatur-
    Zwischenspeicher); sonst entscheidet der SHA-256. Fehlt die Datei, gilt der Stand nicht."""
    kennung = _kennung(pfad)
    if kennung is None or not stand.get("sha256"):
        return False
    try:
        if int(stand.get("groesse") or -1) == kennung[2] and int(float(stand.get("mtime") or -1)) == kennung[1]:
            return True
    except (TypeError, ValueError):
        pass
    return sha256_datei(pfad, rechnen=rechnen) == stand["sha256"]


EIGENE_EXE = ("nemicli.exe", "nemiclic.exe")
SUMMEN_DATEI = "SHA256SUMS.txt"            # legt das Setup neben die exe (installer/aufspielen.py)


def installationsordner() -> str:
    """Ordner des laufenden Programms: bei der exe ihr Ordner, sonst der Quelltext-Ordner."""
    ordner = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    return os.path.normcase(os.path.abspath(str(ordner)))


def in_installation(pfad: str) -> bool:
    try:
        return os.path.normcase(os.path.abspath(str(pfad or ""))).startswith(installationsordner() + os.sep)
    except (ValueError, OSError):
        return False


def _nachweis(pfad: str) -> dict | None:
    """Signierter Nachweis einer Bauprobe neben der exe (nachweis.py), None ohne einen."""
    try:
        from .nachweis import pruefen
        return pruefen(pfad)
    except Exception:
        return None


def gleicht_installierter(name: str, sha256: str) -> bool:
    """Hat die gleichnamige exe dieser Installation genau diese Prüfsumme?"""
    if name.lower() not in EIGENE_EXE or not sha256:
        return False
    return sha256_datei(os.path.join(installationsordner(), name)) == sha256


def eigene_summe(pfad: str) -> str:
    """Abgleich einer NemiCLI-exe mit der SHA256SUMS.txt neben ihr. Leer bei anderen Dateien oder ohne Liste.
    Liste und exe kommen aus demselben Setup: Der Abgleich belegt die installierte Fassung, die Echtheit belegt
    die Signatur. Außerhalb dieser Installation belegt eine Liste nichts – sie kann mit der Datei gekommen sein."""
    p = Path(str(pfad or ""))
    if p.name.lower() not in EIGENE_EXE:
        return ""
    if not in_installation(pfad) and gleicht_installierter(p.name, sha256_datei(str(p))):
        return "die exe ist bytegleich mit der installierten (SHA-256); Dateien daneben belegt das nicht"
    try:
        text = (p.parent / SUMMEN_DATEI).read_text("utf-8", errors="replace")[:20_000]
    except OSError:
        return ""
    if not in_installation(pfad):
        return f"{p.name} liegt nicht in dieser Installation – die {SUMMEN_DATEI} daneben belegt nichts"
    soll = ""
    for zeile in text.splitlines():
        teile = zeile.strip().split(None, 1)
        if len(teile) == 2 and teile[1].strip().lstrip("*").lower() == p.name.lower() and len(teile[0]) == 64:
            soll = teile[0].lower()
            break
    if not soll:
        return f"{p.name} steht nicht in {SUMMEN_DATEI}"
    ist = sha256_datei(str(p))
    if ist and ist == soll:
        return f"SHA-256 stimmt mit {SUMMEN_DATEI} der Installation überein ({ist[:16]}…)"
    if not ist:
        return "SHA-256 nicht berechenbar"
    return f"SHA-256 WEICHT AB von {SUMMEN_DATEI} der Installation: Datei {ist[:16]}…, Liste {soll[:16]}…"


def eigene_bestaetigt(pfad: str) -> bool:
    """NemiCLI-exe, deren SHA-256 mit der SHA256SUMS.txt ihrer Installation übereinstimmt."""
    return eigene_summe(pfad).startswith("SHA-256 stimmt")


LAUT_DATEI = "Signierer laut Datei:"


def signatur_zeile(exe: str) -> str:
    """Eine Zeile für den Alarm – das, was die Persönlichkeit lesen soll."""
    if not exe:
        return ""
    if str(exe).replace("/", "\\").startswith("\\\\") and not str(exe).startswith("\\\\?\\"):
        return "liegt auf einem Netzwerkpfad – nicht geprüft (der Zugriff ginge an den fremden Rechner)"
    s = signatur(exe)
    ort = ("Ordner der Schutzsoftware" if im_schutzrevier(exe) else
           "geschützter Systemordner" if ist_systemort(exe) else "kein Systemordner")
    if s["gueltig"]:
        if (s["signierer"] or "").strip().lower() == "nemicli":
            # selbst erstelltes Zertifikat auf diesem PC: beglaubigt nur NemiCLIs eigene Dateien
            from .ausweis import angemeldete_exe
            name = Path(str(exe)).name.lower()
            eigen = (name == "nemicli-setup.exe" or name.startswith("nemicli-setup-")
                     or name in EIGENE_EXE and in_installation(exe))
            probe = _nachweis(exe) if not eigen and name in EIGENE_EXE else None
            zusatz = ""
            if probe is not None:
                from .nachweis import satz
                zusatz = f" · {satz(probe)}"
            # Ein ungültiger Nachweis wiegt schwerer als die Anmeldung.
            eigen = eigen or (probe["gueltig"] if probe is not None else name in EIGENE_EXE and angemeldete_exe(exe))
            return (f"signiert: NemiCLI (selbst erstellt) · {ort}{zusatz}" if eigen else
                    "VORSICHT: fremde Datei mit dem selbst erstellten NemiCLI-Zertifikat signiert – "
                    f"das darf nur NemiCLI selbst tragen · {ort}{zusatz}")
        return f"signiert: {s['signierer'] or 'gültig, Aussteller unbekannt'} · {ort}"
    if s["status"] == "NotSigned":
        return f"NICHT signiert · {ort}"
    # Name lesbar, Kette nicht gültig: nie „signiert:“ – darauf verlassen sich Vorprüfer und Freigabe.
    name = " ".join(str(s["signierer"] or "").split())
    laut_datei = f"{LAUT_DATEI} {name}, nicht geprüft · " if name else ""
    if s["status"] == "UntrustedRoot":
        return f"{laut_datei}Stammzertifikat Windows unbekannt (selbst erstellt), zählt wie unsigniert · {ort}"
    if s["status"] == "fehlt":
        return "Datei nicht mehr vorhanden (Prozess bereits beendet?)"
    if s["status"] == "unbekannt":
        return f"Signatur nicht prüfbar · {ort}"
    if s["status"] in ("HashMismatch", "NotTrusted"):          # verändert, gesperrt oder abgelaufen: Warnung
        return f"Signatur {s['status']} · {ort}"
    return laut_datei + ort if laut_datei else f"Signatur {s['status']} · {ort}"


# ---------------------------------------------------------------------------
# Ereignisprotokolle (wevtapi.dll)
# ---------------------------------------------------------------------------

def _evt_xml(kanal: str, xpath: str, grenze: int = 60) -> list[str]:
    """Ereignisse als XML, neueste zuerst – über wevtapi.dll im eigenen Prozess."""
    import ctypes
    from ctypes import wintypes as w
    try:
        api = ctypes.WinDLL("wevtapi", use_last_error=True)
    except (OSError, AttributeError):
        return []
    api.EvtQuery.restype = ctypes.c_void_p
    api.EvtQuery.argtypes = [ctypes.c_void_p, w.LPCWSTR, w.LPCWSTR, w.DWORD]
    api.EvtNext.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.POINTER(ctypes.c_void_p),
                            w.DWORD, w.DWORD, ctypes.POINTER(w.DWORD)]
    api.EvtRender.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.DWORD, w.DWORD,
                              ctypes.c_void_p, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
    api.EvtClose.argtypes = [ctypes.c_void_p]
    kanal_pfad, rueckwaerts, als_xml = 0x1, 0x200, 1
    h = api.EvtQuery(None, kanal, xpath, kanal_pfad | rueckwaerts)
    if not h:
        return []
    raus: list[str] = []
    try:
        feld = (ctypes.c_void_p * 16)()
        n = w.DWORD()
        while len(raus) < grenze and api.EvtNext(h, 16, feld, 1000, 0, ctypes.byref(n)):
            for i in range(n.value):
                try:
                    noetig, anzahl = w.DWORD(), w.DWORD()
                    api.EvtRender(None, feld[i], als_xml, 0, None,
                                  ctypes.byref(noetig), ctypes.byref(anzahl))
                    puffer = ctypes.create_unicode_buffer(noetig.value // 2 + 1)
                    if api.EvtRender(None, feld[i], als_xml, noetig.value, puffer,
                                     ctypes.byref(noetig), ctypes.byref(anzahl)):
                        raus.append(puffer.value)
                finally:
                    api.EvtClose(feld[i])
    finally:
        api.EvtClose(h)
    return raus[:grenze]


def _zeit_lokal(system_time: str) -> tuple[float, str]:
    """'2026-09-23T09:17:32.18Z' (UTC) -> (Unix-Zeit, 'dd.mm. HH:MM:SS' Ortszeit)."""
    import calendar
    try:
        t = calendar.timegm(time.strptime(system_time[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return 0.0, "?"
    return float(t), time.strftime("%d.%m. %H:%M:%S", time.localtime(t))


def _zeitraum(von: float, bis: float) -> str:
    a = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(von))
    b = time.strftime("%Y-%m-%dT%H:%M:%S.999Z", time.gmtime(bis))
    return f"TimeCreated[@SystemTime>='{a}' and @SystemTime<='{b}']"


def _zusammenfassen(zeilen: list[str]) -> list[str]:
    """Gleiche Zeilen hintereinander (Windows protokolliert Teilpakete einzeln) → „(7×)“."""
    raus: list[list] = []
    for z in zeilen:
        if raus and raus[-1][0] == z:
            raus[-1][1] += 1
        else:
            raus.append([z, 1])
    return [z if n == 1 else f"{z} ({n}×)" for z, n in raus]


def _daten(wurzel) -> dict[str, str]:
    """<EventData><Data Name='…'>…</Data> als Wörterbuch."""
    raus = {}
    for el in wurzel.iter():
        if el.tag.rsplit("}", 1)[-1] == "Data" and el.get("Name"):
            raus[el.get("Name")] = (el.text or "").strip()
    return raus


# --- Was tat die Paketverwaltung gerade? (AppX-Bereitstellungsprotokoll) ---

_APPX_KANAL = "Microsoft-Windows-AppXDeploymentServer/Operational"
_APPX_IDS = {400: "Bereitstellung gestartet", 404: "Bereitstellung FEHLGESCHLAGEN",
             603: "Vorgang gestartet", 613: "Vorgang gestartet"}


def appx_zeilen(xml_liste: list[str]) -> list[tuple[float, str]]:
    """Protokoll-XML -> [(Zeit, 'HH:MM:SS | Aktion: Paket (von Aufrufer)')], älteste zuerst."""
    import xml.etree.ElementTree as ET
    ns = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}
    raus: list[tuple[float, str]] = []
    for x in xml_liste:
        try:
            wurzel = ET.fromstring(x)
            eid = int(wurzel.findtext("e:System/e:EventID", "0", ns))
        except (ET.ParseError, ValueError):
            continue
        if eid not in _APPX_IDS:
            continue
        zk = wurzel.find("e:System/e:TimeCreated", ns)
        t, wann = _zeit_lokal(zk.get("SystemTime", "") if zk is not None else "")
        d = _daten(wurzel)
        paket = d.get("PackageFullName") or d.get("Path") or ""
        if not paket or paket.upper() == "NULL":
            continue
        aufrufer = d.get("CallingProcess", "")
        zeile = f"{wann[-8:]} | {_APPX_IDS[eid]}: {paket[:160]}"
        if aufrufer:
            zeile += f" (von {aufrufer[:60]})"
        raus.append((t, zeile))
    raus.sort()
    return raus


def appx_kontext(zeit: float, fenster: float = 60.0, timeout: float = 20.0) -> list[str]:
    """Store-/AppX-Pakete, die um `zeit` herum registriert oder entfernt wurden.

    Eine Store-Installation zieht Folgeschritte nach sich – `rundll32 … ShellRefresh`,
    ein Neustart von StartMenuExperienceHost –, die als hohe ML-Anomalien auffallen,
    weil die Eltern-Kind-Beziehungen neu sind. Ohne diesen Kontext bleibt nur Raten;
    mit ihm steht das auslösende Paket namentlich am Alarm.
    """
    if not zeit or os.name != "nt":
        return []
    ids = " or ".join(f"EventID={i}" for i in _APPX_IDS)
    try:
        xml_liste = _evt_xml(_APPX_KANAL,
                             f"*[System[({ids}) and {_zeitraum(zeit - fenster, zeit + fenster)}]]")
        zeilen = _zusammenfassen([z for _, z in appx_zeilen(xml_liste)])
    except Exception:
        return []
    return [z[:300] for z in zeilen][:8]


# --- Was hat Windows Update installiert? ---
#
# Ein kumulatives Update tauscht hunderte Systemdateien, startet TiWorker,
# TrustedInstaller und danach ngen/mscorsvw in neuen Eltern-Kind-Kombinationen.
# „Nach einem Update" ist als Erklärung nur etwas wert, wenn das Update belegt
# ist. Gelesen werden nur zwei Protokolle mit festen Ereignis-IDs; das Ergebnis
# wird 10 Minuten zwischengespeichert.

_WU_ANBIETER = "Microsoft-Windows-WindowsUpdateClient"
_WU_IDS = {19: "installiert", 20: "FEHLGESCHLAGEN", 43: "Installation gestartet"}
_SETUP_IDS = {2: "installiert", 3: "FEHLGESCHLAGEN", 4: "installiert, Neustart nötig"}
_UPDATE_CACHE: dict[tuple, tuple[float, list[str]]] = {}
_UPDATE_CACHE_S = 600


def update_zeilen(xml_liste: list[str]) -> list[tuple[float, str]]:
    """Protokoll-XML -> [(Zeit, Zeile)]. Übernommen werden nur Zeit, Ereignis und
    Update-Name; Rechnername, Benutzer-SIDs und Prozess-IDs bleiben draußen."""
    import xml.etree.ElementTree as ET
    ns = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}
    raus: list[tuple[float, str]] = []
    for x in xml_liste:
        try:
            wurzel = ET.fromstring(x)
        except ET.ParseError:
            continue
        sysk = wurzel.find("e:System", ns)
        if sysk is None:
            continue
        anbieter = (sysk.find("e:Provider", ns).get("Name", "")
                    if sysk.find("e:Provider", ns) is not None else "")
        try:
            eid = int(sysk.findtext("e:EventID", "0", ns))
        except ValueError:
            continue
        zk = sysk.find("e:TimeCreated", ns)
        t, wann = _zeit_lokal(zk.get("SystemTime", "") if zk is not None else "")
        if anbieter == _WU_ANBIETER and eid in _WU_IDS:
            titel = _daten(wurzel).get("updateTitle", "")
            if titel:
                raus.append((t, f"{wann} | Windows Update {_WU_IDS[eid]}: {titel[:160]}"))
        elif anbieter == "Microsoft-Windows-Servicing" and eid in _SETUP_IDS:
            paket = fehler = ""
            for el in wurzel.iter():
                tag = el.tag.rsplit("}", 1)[-1]
                if tag == "PackageIdentifier":
                    paket = (el.text or "").strip()
                elif tag == "ErrorCode":
                    fehler = (el.text or "").strip()
            if not paket.upper().startswith("KB"):
                continue                 # Metadaten-Pakete (FodMetadata …) sagen nichts
            art = _SETUP_IDS[eid]
            if fehler and fehler.lower() not in ("0x0", "0"):
                art = f"FEHLGESCHLAGEN ({fehler})"
            raus.append((t, f"{wann} | Windows-Paket {paket}: {art}"))
    raus.sort()
    return raus


def update_kontext(zeit: float, vorher: float = 24 * 3600, nachher: float = 600) -> list[str]:
    """Windows-Updates im Fenster [zeit − vorher, zeit + nachher], älteste zuerst.

    Leere Liste heißt: im Fenster wurde laut Protokoll nichts installiert – dann
    ist „nach einem Update" als Erklärung nicht belegt.
    """
    if not zeit or os.name != "nt":
        return []
    schluessel = (int(zeit // _UPDATE_CACHE_S), int(vorher), int(nachher))
    jetzt = time.time()
    with _cache_lock:
        treffer = _UPDATE_CACHE.get(schluessel)
    if treffer is not None and jetzt - treffer[0] < _UPDATE_CACHE_S:
        return list(treffer[1])
    zeitraum = _zeitraum(zeit - vorher, zeit + nachher)
    wu = " or ".join(f"EventID={i}" for i in _WU_IDS)
    setup = " or ".join(f"EventID={i}" for i in _SETUP_IDS)
    try:
        xml_liste = (_evt_xml("System", f"*[System[Provider[@Name='{_WU_ANBIETER}'] "
                                        f"and ({wu}) and {zeitraum}]]")
                     + _evt_xml("Setup", f"*[System[({setup}) and {zeitraum}]]"))
        zeilen = _zusammenfassen([z for _, z in update_zeilen(xml_liste)])[-10:]
    except Exception:
        zeilen = []
    with _cache_lock:
        if len(_UPDATE_CACHE) > 50:
            _UPDATE_CACHE.clear()
        _UPDATE_CACHE[schluessel] = (jetzt, zeilen)
    return list(zeilen)
