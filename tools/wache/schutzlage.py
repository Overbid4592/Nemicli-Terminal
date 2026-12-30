"""Schutzlage: wie offen der Rechner ist – nur lesen, ohne Adminrechte. Teil des Systeminventars.

Jeder Eintrag beschreibt einen Zustand. Ändert er sich, entsteht ein neuer Eintrag, den der Abgleich
als neu meldet. Zwei Angaben steuern die Regeln (regeln._schutzlage):

  extra["gut"]    False = unsicherer Zustand; wird auch beim ersten Scan gemeldet
  extra["stufe"]  "hoch" | "mittel" | "keine": Gewicht, wenn der Eintrag nach dem ersten Scan neu ist

  schutz       Schalter: Firewall je Profil, Virenschutz und Firewall-Produkt laut Security Center,
               Netzwerk-Typ je Verbindung, Fernzugriff (RDP, Remoteunterstützung), UAC, Secure Boot,
               LSA-Schutz, SmartScreen
  firewall     aktive Firewall-Regeln, die eingehend zulassen (lokal, Richtlinie, App-Isolation)
  zertifikat   vertrauenswürdige Stammzertifikate je Speicherort
  konto        lokale Konten und Mitglieder der Administratoren
  freigabe     Netzwerkfreigaben
  geraet       USB-Geräte, die je angeschlossen waren (Speicher, Tastaturen, übrige)
  erweiterung  Browser-Erweiterungen (Chrome, Edge, Brave, Firefox)
  udp          UDP-Ports für alle Netze (0.0.0.0, ::) unterhalb der dynamischen Ports

Ohne Adminrechte nicht lesbar und deshalb nicht dabei: das Sicherheitsprotokoll (Anmeldungen) und die
Ausnahmen des Virenschutzes.
"""

from __future__ import annotations

import glob
import json
import os
import re
import struct
import subprocess

from .inventar import Eintrag, _system32

try:
    import winreg
except ImportError:                       # pragma: no cover
    winreg = None

SCHUTZ, FIREWALL, ZERTIFIKAT, KONTO, FREIGABE, GERAET, ERWEITERUNG, UDP = (
    "schutz", "firewall", "zertifikat", "konto", "freigabe", "geraet", "erweiterung", "udp")
ARTEN = (SCHUTZ, FIREWALL, ZERTIFIKAT, KONTO, FREIGABE, GERAET, ERWEITERUNG, UDP)

# Getrennt gelesene Teile (inventar.bereich): scheitert einer, bleiben seine Einträge im Bestand stehen
BEREICHE = {"schutz:programme", "schutz:firewall", "schutz:schalter", "schutz:netz", "konto:konten", "konto:admins",
            FIREWALL, ZERTIFIKAT, FREIGABE, GERAET, ERWEITERUNG, UDP}

HOCH, MITTEL, KEINE = "hoch", "mittel", "keine"
ALLE_NETZE = ("0.0.0.0", "::")
DYNAMISCH_AB = 49152                      # Windows vergibt Ports ab hier selbst und wechselnd

_FW = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
_FW_GPO = r"SOFTWARE\Policies\Microsoft\WindowsFirewall"
_FW_QUELLEN = (("lokal", _FW + r"\FirewallRules"),
               ("App-Isolation", _FW + r"\RestrictedServices\AppIso\FirewallRules"),
               ("Richtlinie", _FW_GPO + r"\FirewallRules"))
_PROFILE = (("Domäne", "DomainProfile", "DomainProfile"), ("Privat", "StandardProfile", "PrivateProfile"),
            ("Öffentlich", "PublicProfile", "PublicProfile"))
_PROTOKOLL = {"1": "ICMPv4", "6": "TCP", "17": "UDP", "58": "ICMPv6"}
_VERSION = re.compile(r"\\\d+(?:\.\d+){1,}(?=\\)")     # …\158.0.4370.61\… – wechselt bei jedem Update

_ZERT_ORTE = (("HKCU Root", "HKCU", r"Software\Microsoft\SystemCertificates\Root\Certificates", HOCH),
              ("Richtlinie Root", "HKLM", r"SOFTWARE\Policies\Microsoft\SystemCertificates\Root\Certificates", HOCH),
              ("Unternehmen Root", "HKLM", r"SOFTWARE\Microsoft\EnterpriseCertificates\Root\Certificates", HOCH),
              ("HKLM Root", "HKLM", r"SOFTWARE\Microsoft\SystemCertificates\ROOT\Certificates", MITTEL),
              # Windows lädt Microsofts Stammzertifikat-Liste bei Bedarf nach: neu ist hier normal
              ("Windows AuthRoot", "HKLM", r"SOFTWARE\Microsoft\SystemCertificates\AuthRoot\Certificates", KEINE))

_BROWSER = (("Chrome", r"Google\Chrome\User Data"), ("Edge", r"Microsoft\Edge\User Data"),
            ("Brave", r"BraveSoftware\Brave-Browser\User Data"))

# Ein Aufruf liest Netzwerk-Typ, Konten und Administratoren. Der Anfang ist NemiCLIs eigener Rahmen
# (regeln.EIGENER_RAHMEN), damit die Wache den eigenen Aufruf nicht als verdächtige PowerShell meldet.
_PS = (
    "$ProgressPreference='SilentlyContinue'; $OutputEncoding = [Console]::OutputEncoding;"
    "$r=@{};"
    "try{$r.netz=@(Get-NetConnectionProfile -ErrorAction Stop|ForEach-Object{"
    "@{n=[string]$_.Name;a=[string]$_.InterfaceAlias;k=[string]$_.NetworkCategory}})}catch{$r.netz_fehler=\"$_\"};"
    "try{$r.konten=@(Get-LocalUser -ErrorAction Stop|ForEach-Object{"
    "@{n=[string]$_.Name;an=[bool]$_.Enabled;sid=[string]$_.SID}})}catch{$r.konten_fehler=\"$_\"};"
    "try{$r.admins=@(Get-LocalGroupMember -SID S-1-5-32-544 -ErrorAction Stop|ForEach-Object{"
    "@{n=[string]$_.Name;sid=[string]$_.SID}})}catch{$r.admins_fehler=\"$_\"};"
    "$j=$r|ConvertTo-Json -Depth 4 -Compress;"
    "$b=[Text.Encoding]::UTF8.GetBytes($j);$s=[Console]::OpenStandardOutput();$s.Write($b,0,$b.Length)"
)


def _wurzel(name: str):
    return {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}[name]


def _werte(wurzel: str, sub: str) -> list[tuple[str, object]]:
    try:
        with winreg.OpenKey(_wurzel(wurzel), sub) as k:
            out, i = [], 0
            while True:
                try:
                    name, wert, _ = winreg.EnumValue(k, i)
                except OSError:
                    return out
                out.append((name, wert))
                i += 1
    except OSError:
        return []


def _wert(wurzel: str, sub: str, name: str, standard=None):
    try:
        with winreg.OpenKey(_wurzel(wurzel), sub) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return standard


def _schluessel(wurzel: str, sub: str) -> list[str]:
    try:
        with winreg.OpenKey(_wurzel(wurzel), sub) as k:
            out, i = [], 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                except OSError:
                    return out
                i += 1
    except OSError:
        return []


def _nutzerort(pfad: str) -> bool:
    from .systemstand import _nutzerort as ort
    return bool(pfad) and ort(pfad)


_texte: dict[str, str] = {}


def text(roh: str) -> str:
    """„@FirewallAPI.dll,-28502“ und „@{Paket?ms-resource://…}“ in lesbaren Text auflösen."""
    if not roh or not roh.startswith("@"):
        return roh or ""
    if roh not in _texte:
        aufgeloest = ""
        try:
            import ctypes
            puffer = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.shlwapi.SHLoadIndirectString(roh, puffer, 1024, None) == 0:
                aufgeloest = puffer.value
        except (OSError, AttributeError, ValueError):
            pass
        _texte[roh] = aufgeloest or roh
    return _texte[roh]


def eintrag(art: str, name: str, detail: str, kennung: str, *, gut: bool = True, stufe: str = KEINE,
            grund: str = "", **extra) -> Eintrag:
    return Eintrag(art, name, detail, kennung=kennung, gut=gut, stufe=stufe, grund=grund, **extra)


# ---------------------------------------------------------------- Security Center

def _produkte(art: str) -> list[dict]:
    """Virenschutz (Av) oder Firewall (Fw) laut Security Center: Name, an, Signaturen aktuell."""
    out = []
    basis = rf"SOFTWARE\Microsoft\Security Center\Provider\{art}"
    for g in _schluessel("HKLM", basis):
        name = str(_wert("HKLM", rf"{basis}\{g}", "DISPLAYNAME", "") or "").strip()
        zustand = _wert("HKLM", rf"{basis}\{g}", "STATE", None)
        if not name or not isinstance(zustand, int):
            continue
        # productState: Bits 12–15 = 1 an (0 aus, 2 pausiert, 3 abgelaufen); Bits 4–7 = 0 Signaturen aktuell
        out.append({"name": name, "an": (zustand >> 12) & 0xF == 1, "aktuell": (zustand >> 4) & 0xF == 0})
    return out


def schutzprogramme() -> list[Eintrag]:
    out = []
    av = _produkte("Av")
    aktiv = sorted(p["name"] for p in av if p["an"])
    if aktiv:
        out.append(eintrag(SCHUTZ, "Virenschutz", "an: " + ", ".join(aktiv), "virenschutz|" + "|".join(aktiv),
                           stufe=MITTEL, grund="Der aktive Virenschutz hat gewechselt."))
    elif av:
        out.append(eintrag(SCHUTZ, "Virenschutz", "keiner aktiv", "virenschutz|keiner", gut=False, stufe=HOCH,
                           grund="Kein Virenschutz ist eingeschaltet."))
    alt = sorted(p["name"] for p in av if p["an"] and not p["aktuell"])
    if alt:
        out.append(eintrag(SCHUTZ, "Virenschutz-Signaturen", "veraltet: " + ", ".join(alt),
                           "signaturen|" + "|".join(alt), gut=False, stufe=MITTEL,
                           grund="Die Erkennungsmuster des Virenschutzes sind nicht aktuell."))
    fw = sorted(p["name"] for p in _produkte("Fw") if p["an"])
    if fw:
        out.append(eintrag(SCHUTZ, "Firewall-Produkt", "an: " + ", ".join(fw), "fw-produkt|" + "|".join(fw),
                           stufe=MITTEL, grund="Die aktive Firewall hat gewechselt."))
    return out


# ---------------------------------------------------------------- Windows-Firewall

def firewall_profile(fremde_firewall: bool = False) -> list[Eintrag]:
    """Je Profil: an/aus und was eingehend ohne Regel passiert. Eine Richtlinie hat Vorrang."""
    out = []
    for anzeige, lokal, gpo in _PROFILE:
        an = _wert("HKLM", rf"{_FW_GPO}\{gpo}", "EnableFirewall", None)
        if an is None:
            an = _wert("HKLM", rf"{_FW}\{lokal}", "EnableFirewall", 1)
        ein = _wert("HKLM", rf"{_FW_GPO}\{gpo}", "DefaultInboundAction", None)
        if ein is None:
            ein = _wert("HKLM", rf"{_FW}\{lokal}", "DefaultInboundAction", 1)     # fehlt = blockieren
        if not an:
            gut = fremde_firewall
            detail = "aus" + (" (eine andere Firewall ist aktiv)" if gut else "")
            grund = "Die Windows-Firewall ist abgeschaltet."
        elif ein == 0:
            gut, detail, grund = False, "an, eingehend alles erlaubt", "Eingehende Verbindungen ohne Regel sind erlaubt."
        else:
            gut, detail, grund = True, "an, eingehend blockiert", ""
        out.append(eintrag(SCHUTZ, f"Firewall {anzeige}", detail, f"firewall|{lokal}|{detail}",
                           gut=gut, stufe=KEINE if gut else HOCH, grund=grund))
    return out


def _regel_felder(roh: str) -> dict[str, list[str]]:
    felder: dict[str, list[str]] = {}
    for teil in str(roh).split("|")[1:]:
        if "=" in teil:
            k, v = teil.split("=", 1)
            felder.setdefault(k, []).append(v)
    return felder


def firewall_regel(roh: str, quelle: str) -> Eintrag | None:
    """Eine Regel aus der Registry – nur aktive, eingehende Erlaubnis-Regeln, sonst None."""
    f = _regel_felder(roh)
    eins = lambda k: (f.get(k) or [""])[0]
    if eins("Active").upper() != "TRUE" or eins("Dir") != "In" or eins("Action") != "Allow":
        return None
    app = os.path.expandvars(eins("App"))
    dienst, paket = eins("Svc"), eins("PFN")
    proto = _PROTOKOLL.get(eins("Protocol"), eins("Protocol") or "alle Protokolle")
    einzeln = ",".join(f.get("LPort", []))
    bereiche = [w for k, werte in f.items() if k.startswith("LPort2_") for w in werte]     # „5000-5010“
    ports = ",".join(f.get("LPort", []) + bereiche) or "alle Ports"
    if any(re.fullmatch(r"[01]-65535", b) for b in bereiche):
        ports = "alle Ports"
    profile = ",".join(sorted(f.get("Profile", []))) or "alle Profile"
    entfernt = ",".join(f.get("RA4", []) + f.get("RA6", [])) or "alle Adressen"
    router = "Router-Durchgang" if eins("Edge").upper() == "TRUE" else (
        "Router-Durchgang auf Nachfrage" if eins("Defer") else "")
    wer = os.path.basename(app) if app else (f"Paket {paket.split('_')[0]}" if paket else "alle Programme")
    if dienst:
        wer += f" (Dienst {dienst})"
    name = text(eins("Name")) or eins("Name") or "?"
    detail = " · ".join(t for t in (f"{proto} {ports}" if proto.startswith(("TCP", "UDP")) else proto,
                                    wer, profile, f"von {entfernt}" if entfernt != "alle Adressen" else "",
                                    router) if t)
    # Portbereiche stehen nicht in der Kennung: sonst gälten bereits erfasste Regeln einmal als neu
    kennung = "|".join((quelle, eins("Name"), _VERSION.sub(r"\\*", app.lower()), dienst.lower(), paket.lower(),
                        proto, einzeln or "alle Ports", profile, entfernt, router))
    offen = (not app and not dienst and not paket and ports == "alle Ports" and entfernt == "alle Adressen"
             and not proto.startswith("ICMP"))
    if eins("Edge").upper() == "TRUE" and not paket:
        # Windows' eigene Grundregeln (ICMPv6, Übermittlungsoptimierung) gehen auch durch den Router
        stufe = MITTEL if _systemort(app) else HOCH
        grund = "Die Regel lässt Verbindungen auch durch den Router aus dem Internet herein."
    elif offen:
        stufe, grund = HOCH, "Die Regel erlaubt jedem Programm jeden Port von überall."
    elif _nutzerort(app):
        stufe, grund = HOCH, "Das Programm liegt in einem Benutzer- oder Temp-Ordner."
    elif app and ports != "alle Ports" and not _nutzerort(app):
        stufe, grund = KEINE, ""
    else:
        stufe, grund = MITTEL, "Ein Programm darf Verbindungen von außen annehmen."
    return eintrag(FIREWALL, name, detail, kennung, stufe=stufe, grund=grund, quelle=quelle, exe=app)


def _systemort(app: str) -> bool:
    """Ohne Programm (Systemregel), „System“ oder ein Programm unter Windows bzw. Program Files."""
    if not app or app.lower() == "system":
        return True
    pfad = os.path.normcase(os.path.abspath(app))
    orte = [os.environ.get(v, "") for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)")]
    return any(o and pfad.startswith(os.path.normcase(o) + os.sep) for o in orte)


def firewall_regeln() -> list[Eintrag]:
    out, gesehen = [], set()
    for quelle, sub in _FW_QUELLEN:
        for _, roh in _werte("HKLM", sub):
            e = firewall_regel(str(roh), quelle) if isinstance(roh, str) else None
            if e is not None and e.id not in gesehen:     # App-Isolation führt dieselbe Regel je Nutzer
                gesehen.add(e.id)
                out.append(e)
    return out


# ---------------------------------------------------------------- Schalter

def schalter() -> list[Eintrag]:
    out = []
    ts = r"SYSTEM\CurrentControlSet\Control\Terminal Server"
    ts_gpo = r"SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services"
    rdp_zu = _wert("HKLM", ts_gpo, "fDenyTSConnections", None)
    if rdp_zu is None:
        rdp_zu = _wert("HKLM", ts, "fDenyTSConnections", 1)
    an = not rdp_zu
    out.append(eintrag(SCHUTZ, "Remotedesktop (RDP)", "an" if an else "aus", f"rdp|{an}", gut=not an,
                       stufe=HOCH if an else KEINE, grund="Fremde können sich per Remotedesktop anmelden." if an else ""))
    hilfe = _wert("HKLM", ts_gpo, "fAllowToGetHelp", None)
    if hilfe is None:
        hilfe = _wert("HKLM", r"SYSTEM\CurrentControlSet\Control\Remote Assistance", "fAllowToGetHelp", 0)
    an = bool(hilfe)
    out.append(eintrag(SCHUTZ, "Remoteunterstützung", "an" if an else "aus", f"remotehilfe|{an}", gut=not an,
                       stufe=MITTEL if an else KEINE,
                       grund="Einladungen zur Remoteunterstützung sind erlaubt (die Firewall blockt sie im Profil "
                             "„Öffentlich“). Abschalten: Systemeigenschaften → Remote." if an else ""))
    pol = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System"
    lua, frage, sicher = (_wert("HKLM", pol, n, d) for n, d in
                          (("EnableLUA", 1), ("ConsentPromptBehaviorAdmin", 5), ("PromptOnSecureDesktop", 1)))
    if not lua:
        uac, gut, stufe = "aus", False, HOCH
    elif frage == 0:
        uac, gut, stufe = "an, ohne Nachfrage", False, MITTEL
    elif not sicher:
        uac, gut, stufe = "an, Nachfrage ohne sicheren Desktop", False, MITTEL
    else:
        uac, gut, stufe = "an", True, KEINE
    out.append(eintrag(SCHUTZ, "Benutzerkontensteuerung (UAC)", uac, f"uac|{uac}", gut=gut, stufe=stufe,
                       grund="" if gut else "Programme bekommen Adminrechte ohne die übliche Nachfrage."))
    sb = _wert("HKLM", r"SYSTEM\CurrentControlSet\Control\SecureBoot\State", "UEFISecureBootEnabled", None)
    if sb is not None:
        out.append(eintrag(SCHUTZ, "Secure Boot", "an" if sb else "aus", f"secureboot|{bool(sb)}", gut=bool(sb),
                           stufe=KEINE if sb else MITTEL,
                           grund="" if sb else "Beim Start prüft der Rechner nicht, ob der Startcode echt ist."))
    ppl = _wert("HKLM", r"SYSTEM\CurrentControlSet\Control\Lsa", "RunAsPPL", 0)
    out.append(eintrag(SCHUTZ, "LSA-Schutz", "an" if ppl else "aus", f"lsa|{bool(ppl)}", gut=bool(ppl),
                       stufe=KEINE if ppl else MITTEL,
                       grund="" if ppl else "Gespeicherte Anmeldedaten im Arbeitsspeicher sind nicht extra geschützt."))
    ss_pol = _wert("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "EnableSmartScreen", None)
    ss = str(_wert("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer", "SmartScreenEnabled", "") or "")
    an = ss_pol != 0 and ss.lower() != "off"
    out.append(eintrag(SCHUTZ, "SmartScreen", "an" if an else "aus", f"smartscreen|{an}", gut=an,
                       stufe=KEINE if an else MITTEL,
                       grund="" if an else "Unbekannte Programme aus dem Internet starten ohne Warnung."))
    return out


# ---------------------------------------------------------------- Netzwerk-Typ, Konten (PowerShell)

def _powershell(timeout: int = 40) -> dict:
    ps = _system32(r"WindowsPowerShell\v1.0\powershell.exe")
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", _PS], capture_output=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(r.stdout.decode("utf-8", "replace") or "{}")


def _liste(wert) -> list[dict]:
    if isinstance(wert, dict):
        return [wert]
    return [w for w in (wert or []) if isinstance(w, dict)]


def netz_und_konten(daten: dict) -> list[Eintrag]:
    out = []
    for n in _liste(daten.get("netz")):
        art = {"Public": "Öffentlich", "Private": "Privat", "DomainAuthenticated": "Domäne"}.get(n.get("k"), n.get("k"))
        gut = art == "Öffentlich"
        out.append(eintrag(SCHUTZ, f"Netzwerk-Typ {n.get('a') or '?'}", f"{art} ({n.get('n') or '?'})",
                           f"netz|{n.get('a')}|{art}", gut=gut, stufe=KEINE if gut else MITTEL,
                           grund="" if gut else "Im Typ „Privat“ oder „Domäne“ öffnet Windows Freigaben und "
                                               "Geräteerkennung für das lokale Netz."))
    for k in _liste(daten.get("konten")):
        sid, an = str(k.get("sid") or ""), bool(k.get("an"))
        eingebaut = sid.endswith(("-500", "-501"))          # Administrator, Gast
        if not an:
            gut, stufe, grund = True, KEINE, ""
        elif sid.endswith("-501"):
            gut, stufe, grund = False, HOCH, "Das Gastkonto ist aktiv – jeder kann sich ohne Kennwort anmelden."
        elif eingebaut:
            gut, stufe, grund = False, HOCH, "Das eingebaute Administrator-Konto ist aktiv."
        else:
            gut, stufe, grund = True, MITTEL, "Ein neues Benutzerkonto ist aktiv."
        out.append(eintrag(KONTO, f"Konto {k.get('n')}", "aktiv" if an else "deaktiviert", f"konto|{sid}|{an}",
                           gut=gut, stufe=stufe, grund=grund))
    for a in _liste(daten.get("admins")):
        out.append(eintrag(KONTO, f"Administrator {a.get('n')}", "Mitglied der Administratoren",
                           f"admin|{a.get('sid')}", stufe=HOCH, grund="Ein Konto hat Adminrechte bekommen."))
    return out


# ---------------------------------------------------------------- Stammzertifikate

def _zert_der(blob: bytes) -> bytes:
    """Das Zertifikat (Eigenschaft 32) aus dem Registry-Blob: je Eintrag ID, Reserviert, Länge, Daten."""
    i = 0
    while i + 12 <= len(blob):
        pid, _, laenge = struct.unpack_from("<III", blob, i)
        i += 12
        if pid == 32:
            return blob[i:i + laenge]
        i += laenge
    return b""


def _zert_name(der: bytes) -> str:
    if not der:
        return ""
    try:
        import ctypes
        from ctypes import wintypes as w
        c = ctypes.WinDLL("crypt32")
        c.CertCreateCertificateContext.restype = ctypes.c_void_p
        c.CertCreateCertificateContext.argtypes = [w.DWORD, ctypes.c_char_p, w.DWORD]
        c.CertGetNameStringW.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p, w.LPWSTR, w.DWORD]
        c.CertFreeCertificateContext.argtypes = [ctypes.c_void_p]
        ctx = c.CertCreateCertificateContext(0x10001, der, len(der))      # X509 | PKCS7
        if not ctx:
            return ""
        try:
            puffer = ctypes.create_unicode_buffer(512)
            c.CertGetNameStringW(ctx, 4, 0, None, puffer, 512)              # einfacher Anzeigename
            return puffer.value
        finally:
            c.CertFreeCertificateContext(ctx)
    except (OSError, AttributeError, ValueError):
        return ""


def zertifikate() -> list[Eintrag]:
    out = []
    for ort, wurzel, sub, stufe in _ZERT_ORTE:
        for fingerabdruck in _schluessel(wurzel, sub):
            blob = _wert(wurzel, rf"{sub}\{fingerabdruck}", "Blob", b"")
            name = _zert_name(_zert_der(blob)) if isinstance(blob, bytes) else ""
            out.append(eintrag(ZERTIFIKAT, name or fingerabdruck, f"{ort} · SHA-1 {fingerabdruck}",
                               f"{ort}|{fingerabdruck.upper()}", stufe=stufe,
                               grund="Ein neues Stammzertifikat könnte verschlüsselte Verbindungen (https) "
                                     "mitlesen lassen." if stufe != KEINE else "", ort=ort))
    return out


# ---------------------------------------------------------------- Freigaben, Geräte

def freigaben() -> list[Eintrag]:
    out = []
    for name, wert in _werte("HKLM", r"SYSTEM\CurrentControlSet\Services\LanmanServer\Shares"):
        zeilen = wert if isinstance(wert, list) else str(wert).split("\0")
        pfad = next((z[5:] for z in zeilen if str(z).startswith("Path=")), "")
        laufwerk = bool(re.fullmatch(r"[A-Za-z]:\\?", pfad))
        out.append(eintrag(FREIGABE, name, pfad, f"freigabe|{name}|{pfad}", stufe=HOCH if laufwerk else MITTEL,
                           grund="Ein ganzes Laufwerk ist im Netz freigegeben." if laufwerk
                           else "Ein Ordner ist im Netz freigegeben."))
    return out


def _geraetename(sub: str) -> str:
    for feld in ("FriendlyName", "DeviceDesc"):
        w = str(_wert("HKLM", sub, feld, "") or "")
        if w:
            return w.rsplit(";", 1)[-1]                       # „@input.inf,%hid…%;USB-Eingabegerät“
    return ""


def geraete() -> list[Eintrag]:
    out = []
    enum = r"SYSTEM\CurrentControlSet\Enum"
    for bus, nur_tastatur in (("USBSTOR", False), ("USB", False), ("HID", True)):
        for hw in _schluessel("HKLM", rf"{enum}\{bus}"):
            for inst in _schluessel("HKLM", rf"{enum}\{bus}\{hw}"):
                sub = rf"{enum}\{bus}\{hw}\{inst}"
                klasse = str(_wert("HKLM", sub, "Class", "") or "")
                tastatur = klasse.lower() == "keyboard"
                if nur_tastatur and not tastatur:
                    continue
                if bus == "USBSTOR":
                    stufe, art, grund = MITTEL, "USB-Speicher", "Ein neuer USB-Speicher war angeschlossen."
                elif tastatur:
                    stufe, art, grund = MITTEL, "Tastatur", ("Eine neue Tastatur war angeschlossen – auch getarnte "
                                                            "USB-Geräte melden sich als Tastatur und tippen Befehle.")
                else:
                    stufe, art, grund = KEINE, klasse or "USB-Gerät", ""
                out.append(eintrag(GERAET, _geraetename(sub) or hw, f"{art} · {bus}\\{hw}",
                                   f"geraet|{bus}\\{hw}\\{inst}".lower(), stufe=stufe, grund=grund))
    return out


# ---------------------------------------------------------------- Browser-Erweiterungen

def _manifest_name(ordner: str, manifest: dict) -> str:
    name = str(manifest.get("name") or "")
    m = re.fullmatch(r"__MSG_(\w+)__", name)
    if not m:
        return name
    for sprache in (manifest.get("default_locale"), "de", "en", "en_US"):
        if not sprache:
            continue
        try:
            with open(os.path.join(ordner, "_locales", sprache, "messages.json"), encoding="utf-8-sig") as f:
                texte = {k.lower(): v for k, v in json.load(f).items()}
            wert = texte.get(m.group(1).lower(), {}).get("message")
            if wert:
                return str(wert)
        except (OSError, ValueError, AttributeError):
            continue
    return name


def erweiterungen() -> list[Eintrag]:
    out = []
    lokal = os.environ.get("LOCALAPPDATA", "")
    for browser, sub in _BROWSER:
        for manifest in glob.glob(os.path.join(lokal, sub, "*", "Extensions", "*", "*", "manifest.json")):
            teile = manifest.replace("/", "\\").split("\\")
            profil, kennung = teile[-5], teile[-3]
            try:
                with open(manifest, encoding="utf-8-sig") as f:
                    name = _manifest_name(os.path.dirname(manifest), json.load(f))
            except (OSError, ValueError):
                name = ""
            e = eintrag(ERWEITERUNG, name or kennung, f"{browser} · {profil} · {kennung}",
                        f"{browser}|{profil}|{kennung}".lower(), stufe=MITTEL,
                        grund="Eine Browser-Erweiterung kann alles mitlesen, was im Browser passiert.")
            if e.id not in {x.id for x in out}:                 # mehrere Versionen derselben Erweiterung
                out.append(e)
    for datei in glob.glob(os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox", "Profiles", "*",
                                        "extensions.json")):
        profil = os.path.basename(os.path.dirname(datei))
        try:
            with open(datei, encoding="utf-8") as f:
                addons = json.load(f).get("addons") or []
        except (OSError, ValueError, AttributeError):
            continue
        for a in addons:
            if a.get("type") != "extension" or a.get("location") != "app-profile":
                continue
            name = (a.get("defaultLocale") or {}).get("name") or a.get("id") or "?"
            out.append(eintrag(ERWEITERUNG, name, f"Firefox · {profil} · {a.get('id')}",
                               f"firefox|{profil}|{a.get('id')}".lower(), stufe=MITTEL,
                               grund="Eine Browser-Erweiterung kann alles mitlesen, was im Browser passiert."))
    return out


# ---------------------------------------------------------------- UDP für alle Netze

def udp_ports() -> list[Eintrag]:
    import psutil
    out, gesehen = [], set()
    for c in psutil.net_connections(kind="udp"):
        if not c.laddr or c.laddr.ip not in ALLE_NETZE or c.laddr.port >= DYNAMISCH_AB:
            continue
        name, exe = "", ""
        if c.pid:
            try:
                p = psutil.Process(c.pid)
                name = p.name()
                exe = p.exe() or ""
            except (psutil.Error, OSError):
                pass
        e = eintrag(UDP, f"{c.laddr.ip}:{c.laddr.port}", name, f"{c.laddr.ip}:{c.laddr.port}|{name}".lower(),
                    stufe=HOCH if _nutzerort(exe) else MITTEL,
                    grund="Ein Programm aus einem Benutzer- oder Temp-Ordner lauscht für alle Netze."
                    if _nutzerort(exe) else "Ein Programm lauscht für alle Netze.",
                    port=c.laddr.port, exe=exe, protokoll="UDP")
        if e.id not in gesehen:
            gesehen.add(e.id)
            out.append(e)
    return out


# ---------------------------------------------------------------- alles

def scan(fehler: list[str] | None = None, gescheitert: set[str] | None = None) -> list[Eintrag]:
    """Alle Teile; ein scheiternder Teil landet in `fehler` und sein Bereich in `gescheitert`, die übrigen laufen
    weiter."""
    fehler = fehler if fehler is not None else []
    gescheitert = gescheitert if gescheitert is not None else set()
    if winreg is None:
        return []
    out: list[Eintrag] = []
    programme: list[Eintrag] = []
    try:
        programme = schutzprogramme()
    except Exception as exc:
        fehler.append(f"Schutzprogramme: {exc!r}")
        gescheitert.add("schutz:programme")
    out += programme
    fremde = any(e.name == "Firewall-Produkt" for e in programme)
    teile = [("Firewall", lambda: firewall_profile(fremde), "schutz:firewall"),
             ("Firewall-Regeln", firewall_regeln, FIREWALL), ("Schalter", schalter, "schutz:schalter"),
             ("Zertifikate", zertifikate, ZERTIFIKAT), ("Freigaben", freigaben, FREIGABE),
             ("Geräte", geraete, GERAET), ("Erweiterungen", erweiterungen, ERWEITERUNG), ("UDP", udp_ports, UDP)]
    for label, fn, teil in teile:
        try:
            out += fn()
        except Exception as exc:
            fehler.append(f"{label}: {exc!r}")
            gescheitert.add(teil)
    ps = {"netz": "schutz:netz", "konten": "konto:konten", "admins": "konto:admins"}
    try:
        daten = _powershell()
        for teil, name in ps.items():
            if daten.get(f"{teil}_fehler"):
                fehler.append(f"{teil}: {str(daten[f'{teil}_fehler'])[:200]}")
            if teil not in daten:                          # Fehler oder gar keine Antwort
                gescheitert.add(name)
        out += netz_und_konten(daten)
    except Exception as exc:
        fehler.append(f"Netzwerk-Typ/Konten: {exc!r}")
        gescheitert.update(ps.values())
    return out
