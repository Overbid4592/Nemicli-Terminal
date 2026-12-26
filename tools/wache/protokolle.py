"""protokolle.py - Sensor für Windows-Ereignisprotokolle, die ohne Adminrechte lesbar sind.

Vorbild: Hayabusa und Chainsaw (Erkennung aus Ereignisprotokollen). Gelesen wird über wevtapi.dll im eigenen
Prozess (herkunft._evt_xml), nie das Security-Protokoll und nie Protokolle der Schutzsoftware.

  System 7045                 Dienst installiert       → Inventar sofort neu (R011 meldet mit allen Angaben)
  TaskScheduler 106           Aufgabe angelegt         → Inventar sofort neu
  WMI-Activity 5861           dauerhaftes WMI-Abo      → R017
  PowerShell 4104 (Warnung)   von Windows als verdächtig markiertes Skript → nur Beleg, kein Alarm
                              (auf einem Alltagsrechner Hunderte am Tag, fast alle von normalen Werkzeugen)
  Firewall 2097/2099          Regel angelegt/geändert, nur eingehend + zulassen → Schutzlage sofort neu
  Firewall 2082 · 2010        Einstellung geändert · Netzwerk-Typ geändert     → Schutzlage sofort neu
  Kernel-PnP 400              USB-, HID- oder Bluetooth-Gerät eingerichtet     → Schutzlage sofort neu
  BITS-Client 3               Download-Auftrag angelegt                        → R033

Beim ersten Durchlauf wird nur der Stand gemerkt – Altes wird nicht nachgemeldet. Ein Kanal, der sich nicht
lesen lässt (abgeschaltet, kein Zugriff), liefert einfach nichts.
"""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET

from . import herkunft
from .ereignisse import SYSTEM, Ereignis

_FIREWALL = "Microsoft-Windows-Windows Firewall With Advanced Security/Firewall"
# (Kanal, Ereignis-IDs, Zusatz im System-Teil, Art, Bedingung an die EventData)
QUELLEN = (
    ("System", (7045,), "", "dienst_installiert", ""),
    ("Microsoft-Windows-TaskScheduler/Operational", (106,), "", "aufgabe_angelegt", ""),
    ("Microsoft-Windows-WMI-Activity/Operational", (5861,), "", "wmi_dauerabo", ""),
    ("Microsoft-Windows-PowerShell/Operational", (4104,), " and (Level=3)", "powershell_verdaechtig", ""),
    # Windows legt laufend eigene Regeln an und löscht sie: gelesen werden nur Regeln, die eingehend zulassen
    (_FIREWALL, (2097, 2099), "", "firewall_regel",
     "EventData[Data[@Name='Direction']='1' and Data[@Name='Action']='3']"),
    (_FIREWALL, (2082,), "", "firewall_einstellung", ""),
    (_FIREWALL, (2010,), "", "netzwerk_typ", ""),
    ("Microsoft-Windows-Kernel-PnP/Configuration", (400,), "", "geraet_neu", ""),
    ("Microsoft-Windows-Bits-Client/Operational", (3,), "", "bits_auftrag", ""),
)
INSTALLATION = {"evtlog_dienst_installiert", "evtlog_aufgabe_angelegt"}
SCHUTZLAGE = {"evtlog_firewall_regel", "evtlog_firewall_einstellung", "evtlog_netzwerk_typ", "evtlog_geraet_neu"}
_PROFIL_BITS = ((1, "Domäne"), (2, "Privat"), (4, "Öffentlich"))
_GERAET_BUSSE = ("USB\\", "USBSTOR\\", "HID\\", "BTHENUM\\", "BTHLE\\", "SCSI\\")


def _profile(wert: str) -> str:
    try:
        n = int(wert)
    except (TypeError, ValueError):
        return wert or "?"
    if n == 0x7FFFFFFF:
        return "alle Profile"
    if n & 0x80000000:                                   # Windows: noch kein Profil zugeordnet
        return "keins"
    return ", ".join(name for bit, name in _PROFIL_BITS if n & bit) or "keins"


def _abfrage(ids: tuple, zusatz: str, daten: str, ab: int | None = None) -> str:
    wahl = " or ".join(f"EventID={i}" for i in ids)
    seit = f" and (EventRecordID>{ab})" if ab is not None else ""
    return f"*[System[({wahl}){zusatz}{seit}]{' and ' + daten if daten else ''}]"
_NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"
SKRIPT_MAX = 1500
ABFRAGE_N = 50                 # neueste Ereignisse je Kanal und Durchlauf
NACHHOLEN_N = 1000             # bei einer Flut höchstens so viele seit dem letzten Stand


def lesen(xml: str) -> dict | None:
    """{rec, zeit, felder} aus dem XML eines Ereignisses – Felder aus EventData oder UserData."""
    try:
        wurzel = ET.fromstring(xml)
    except ET.ParseError:
        return None
    system = wurzel.find(f"{_NS}System")
    if system is None:
        return None
    try:
        rec = int(system.findtext(f"{_NS}EventRecordID") or 0)
        eid = int(system.findtext(f"{_NS}EventID") or 0)
    except ValueError:
        return None
    zeit_el = system.find(f"{_NS}TimeCreated")
    zeit = herkunft._zeit_lokal(zeit_el.get("SystemTime", ""))[0] if zeit_el is not None else 0.0
    felder: dict[str, str] = {}
    daten = wurzel.find(f"{_NS}EventData")
    if daten is not None:
        for d in daten:
            if d.get("Name"):
                felder[d.get("Name")] = (d.text or "").strip()
    nutzer = wurzel.find(f"{_NS}UserData")
    if nutzer is not None:
        for el in nutzer.iter():
            name = el.tag.split("}")[-1]
            if len(el) == 0 and (el.text or "").strip():
                felder[name] = el.text.strip()
    return {"rec": rec, "eid": eid, "zeit": zeit or time.time(), "felder": felder}


def ereignis(art: str, d: dict) -> Ereignis | None:
    f = d["felder"]
    if art == "dienst_installiert":
        name, bild = f.get("ServiceName", "?"), f.get("ImagePath", "")
        from .systemstand import programmpfad
        return Ereignis(SYSTEM, "evtlog_dienst_installiert", f"Dienst installiert (Protokoll): {name} ({bild})",
                        zeit=d["zeit"], exe=programmpfad(bild) if bild else "", cmdline=bild[:500],
                        nutzer=f.get("AccountName", ""), extra={"dienst": name, "start": f.get("StartType", "")})
    if art == "aufgabe_angelegt":
        name = f.get("TaskName", "?")
        from .systemstand import aufgabe_aktion_aus_xml, aufgabe_aufloesen, aufgabe_ziel
        # Das Protokoll trägt die Aufgaben-XML mit – sie gilt auch, wenn die Aufgabe inzwischen gelöscht ist.
        ziel = aufgabe_ziel(aufgabe_aktion_aus_xml(f.get("TaskContent", ""))) or aufgabe_aufloesen(name)
        extra = {"aufgabe": name, **({"aktion": ziel["beschreibung"]} if ziel else {})}
        return Ereignis(SYSTEM, "evtlog_aufgabe_angelegt", f"Geplante Aufgabe angelegt (Protokoll): {name}",
                        zeit=d["zeit"], nutzer=f.get("UserContext", ""), exe=ziel.get("pfad", ""), extra=extra)
    if art == "wmi_dauerabo":
        consumer = f.get("CONSUMER") or f.get("Consumer") or "?"
        return Ereignis(SYSTEM, "evtlog_wmi_dauerabo",
                        f"Dauerhaftes WMI-Abo angelegt: {consumer} · Filter: {f.get('ESS', '?')} · "
                        f"Namensraum {f.get('Namespace', '?')}",
                        zeit=d["zeit"], cmdline=(f.get("PossibleCause") or "")[:500],
                        extra={"consumer": consumer[:200]})
    if art == "powershell_verdaechtig":
        skript = f.get("ScriptBlockText", "")
        from .regeln import EIGENER_RAHMEN
        # Der Rahmen ist öffentlich und das Protokoll nennt keinen Elternprozess: nur vermerken, nie übergehen.
        rahmen = " ".join(skript.lower().split()).startswith(EIGENER_RAHMEN)
        pfad = f.get("Path", "")
        return Ereignis(SYSTEM, "evtlog_powershell_verdaechtig",
                        "PowerShell-Skript, das Windows als verdächtig markiert hat"
                        + (f": {pfad}" if pfad else "") + (" · beginnt wie NemiCLIs eigene Aufrufe" if rahmen else ""),
                        zeit=d["zeit"], prozess="powershell.exe", cmdline=" ".join(skript.split())[:SKRIPT_MAX],
                        datei=pfad, extra={"skriptblock": f.get("ScriptBlockId", "")})
    wer = f.get("ModifyingApplication") or ""
    von = f" · geändert von {wer}" if wer else ""
    if art == "firewall_regel":
        from .schutzlage import text
        app = f.get("ApplicationPath") or ""
        name = text(f.get("RuleName") or "") or "?"
        was = "geändert" if d.get("eid") == 2099 else "angelegt"
        return Ereignis(SYSTEM, "evtlog_firewall_regel",
                        f"Firewall-Regel nach innen {was}: {name} – {app or 'alle Programme'}, "
                        f"Ports {f.get('LocalPorts') or 'alle'}, {_profile(f.get('Profiles', ''))}"
                        + (", Router-Durchgang" if f.get("EdgeTraversal") not in ("", "0", None) else "") + von,
                        zeit=d["zeit"], exe=app, prozess=wer.replace("/", "\\").rsplit("\\", 1)[-1],
                        extra={"regel": name[:200], "aenderer": wer[:300]})
    if art == "firewall_einstellung":
        typ = {"1": "Firewall eingeschaltet"}.get(f.get("SettingType", ""), f"Einstellung {f.get('SettingType', '?')}")
        return Ereignis(SYSTEM, "evtlog_firewall_einstellung",
                        f"Firewall-Einstellung ({_profile(f.get('Profiles', ''))}): {typ} = "
                        f"{f.get('SettingValueString') or f.get('SettingValue') or '?'}{von}",
                        zeit=d["zeit"], prozess=wer.replace("/", "\\").rsplit("\\", 1)[-1],
                        extra={"aenderer": wer[:300]})
    if art == "netzwerk_typ":
        return Ereignis(SYSTEM, "evtlog_netzwerk_typ",
                        f"Netzwerk-Typ geändert ({f.get('InterfaceName') or '?'}): "
                        f"{_profile(f.get('OldProfile', ''))} → {_profile(f.get('NewProfile', ''))}", zeit=d["zeit"])
    if art == "geraet_neu":
        gid = f.get("DeviceInstanceId") or ""
        if not gid.upper().startswith(_GERAET_BUSSE):
            return None
        return Ereignis(SYSTEM, "evtlog_geraet_neu",
                        f"Gerät eingerichtet: {gid} ({f.get('DriverProvider') or '?'})", zeit=d["zeit"],
                        extra={"geraet": gid[:300]})
    if art == "bits_auftrag":
        pfad = f.get("processPath") or ""
        return Ereignis(SYSTEM, "evtlog_bits_auftrag",
                        f"BITS-Download-Auftrag angelegt: „{f.get('jobTitle') or '?'}“ von {pfad or '?'}",
                        zeit=d["zeit"], exe=pfad, prozess=pfad.replace("/", "\\").rsplit("\\", 1)[-1],
                        nutzer=f.get("jobOwner", ""), extra={"auftrag": (f.get("jobTitle") or "")[:200]})
    return None


class ProtokollSensor:
    name = "protokolle"

    def __init__(self, intervall: float = 30.0, abfragen=None):
        self.intervall = intervall
        self._abfragen = abfragen or herkunft._evt_xml
        self._stand: dict[tuple, int] = {}              # Quelle → höchste gesehene EventRecordID
        self._fehler: list[str] = []                    # übersprungene Einträge, holt SensorThread ab

    def sammeln(self) -> list[Ereignis]:
        out: list[Ereignis] = []
        for kanal, ids, zusatz, art, daten in QUELLEN:
            # Mehrere Quellen teilen sich einen Kanal: der Stand gilt je Quelle, nicht je Kanal
            q = (kanal, art)
            roh = self._abfragen(kanal, _abfrage(ids, zusatz, daten), ABFRAGE_N)
            eintraege = [d for d in (lesen(x) for x in roh) if d is not None]
            hoechste = max((d["rec"] for d in eintraege), default=0)
            stand = self._stand.get(q)
            if stand and eintraege and len(roh) >= ABFRAGE_N and min(d["rec"] for d in eintraege) > stand:
                # Flut: die neuesten ABFRAGE_N reichen nicht bis zum letzten Stand – den Rest gezielt nachholen.
                mehr = self._abfragen(kanal, _abfrage(ids, zusatz, daten, stand), NACHHOLEN_N)
                eintraege = [d for d in (lesen(x) for x in mehr) if d is not None] or eintraege
            if q not in self._stand:                    # erster Durchlauf: nur den Stand merken
                self._stand[q] = hoechste
                continue
            if eintraege and hoechste < self._stand[q]:       # Protokoll geleert: Nummern beginnen neu
                self._stand[q] = 0
            neu = sorted((d for d in eintraege if d["rec"] > self._stand[q]), key=lambda d: d["rec"])
            self._stand[q] = max(self._stand[q], hoechste)
            for d in neu:
                try:                                    # ein kaputter Eintrag kostet nicht die übrigen
                    e = ereignis(art, d)
                except Exception as exc:
                    self._fehler.append(f"{art}: {type(exc).__name__}: {str(exc)[:120]}")
                    continue
                if e is not None:
                    out.append(e)
        return out

    def fehler_abholen(self) -> list[str]:
        """Fehler einzelner Einträge seit dem letzten Abholen (der Durchlauf selbst lief weiter)."""
        raus, self._fehler = self._fehler, []
        return raus
