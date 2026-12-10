"""CVE-001: installierte Software mit bekannter Schwachstelle (Gefahrenwissen aus learned/gefahren.db und den
aktiv angegriffenen Lücken der Gefahren-Runde, CISA-KEV über die NVD) sowie Schadpakete unter den Python-Paketen
(OSV.dev). KEV-Treffer gelten ohne CVSS-Grenze und machen den Alarm kritisch. Dazu je beobachtetem lokalen
KI-Server ein Alarm, sobald neue Sicherheitsmeldungen (hoch/kritisch) erscheinen (gefahrenrunde.KI_SERVER).

Abgleich nur gegen das Software-Inventar (Uninstall: Name, Version, Hersteller, Ort) und bewusst vorsichtig:
Produkt und Hersteller passen eindeutig, die Version liegt sicher in einem betroffenen Bereich, CVSS ≥ 7.0
(gefahren.betroffen_fuer). Je Programm EIN Alarm mit Anzahl, höchster CVSS und bis zu IDS_ZEIGEN IDs.
Läuft nach einem CVE-Import und nach dem Inventar, nicht im Ereignis-Takt.

Ein Treffer erhöht nur die Gefahr: nie gedämpft (regeln.NIE_GEDAEMPFT), die KI schaltet die Regel nicht
stumm (justierung.NIE_STUMM_KI), der Vorprüfer schließt nichts mit Gefahrenhinweis, und solange der Alarm
offen ist, lernt die Wache das Verhalten des Programms nicht als Normalbild (speicher.gefahr_orte).
"""
from __future__ import annotations

import os
from pathlib import Path

from .ereignisse import Alarm, Schwere

REGEL = "CVE-001"
CVSS_AB = 7.0
IDS_ZEIGEN = 5
IDS_MERKEN = 500


def _stumm() -> tuple[bool, set]:
    """CVE-001 ganz stumm (nur der Nutzer) oder einzelne Paare still."""
    try:
        from .justierung import einstellungen
        from .regeln import stumme_paare
        e = einstellungen()
        return REGEL in set(e.get("stumme_regeln") or []), stumme_paare(e)
    except Exception:
        return False, set()


def ort_norm(ort: str) -> str:
    """Installationsordner als Präfix (klein, mit \\ am Ende) – '' wenn zu allgemein oder im Windows-Ordner."""
    o = str(ort or "").strip().strip('"').strip()
    if len(o) < 4 or not (o[1:3] == ":\\" or o[1:3] == ":/"):
        return ""
    try:
        p = os.path.normcase(os.path.abspath(o)).rstrip("\\/")
    except (TypeError, ValueError):
        return ""
    if len(Path(p).parts) < 3:                          # C:\ oder C:\Program Files: zu allgemein
        return ""
    windows = os.path.normcase(os.path.abspath(os.environ.get("SystemRoot") or r"C:\Windows")).rstrip("\\")
    if p == windows or p.startswith(windows + "\\"):
        return ""
    return p + "\\"


def hinweise(sp, ereignis) -> list[str]:
    """„⚠ bekannt verwundbar: CVE-…“ zum Programm eines Ereignisses (liegt im Ort einer betroffenen Software)."""
    exe = str(getattr(ereignis, "exe", "") or "") if ereignis is not None else ""
    if not exe:
        return []
    try:
        zeilen = sp.gefahr_fuer_exe(exe)
    except Exception:
        return []
    try:
        from .gefahrenrunde import kev_ids
        aktiv = kev_ids()
    except Exception:
        aktiv = set()
    out = []
    for g in zeilen:
        ids = [i for i in str(g.get("ids") or "").split(",") if i]
        mehr = f" (+{int(g.get('anzahl') or 0) - 3} weitere)" if int(g.get("anzahl") or 0) > 3 else ""
        angegriffen = [i for i in ids if i in aktiv]
        out.append(f"⚠ bekannt verwundbar: {', '.join(ids[:3])}{mehr} – {g.get('name')} {g.get('version')}, "
                   f"höchste CVSS {float(g.get('max_cvss') or 0):.1f}"
                   + (f" · 🔥 aktiv angegriffen laut CISA-KEV: {', '.join(angegriffen[:3])}" if angegriffen else ""))
    return out


def pruefen(speicher, db=None) -> dict:
    """Software-Inventar gegen die CVE-Liste und die aktiv angegriffenen Lücken (CISA-KEV, gefahrenrunde),
    dazu Schadpakete unter den Python-Paketen. Schreibt die Tabelle `gefahr` neu und meldet je betroffenem
    Programm einen Alarm – derselbe Stand (Programm, Version, IDs) meldet nicht noch einmal."""
    import gefahren
    from . import gefahrenrunde as GR
    c = gefahren.lesen_verbindung(db) if gefahren.vorhanden(db) else None
    kev, pakete = GR.kev_laden(), [p for p in GR.paket_funde() if p.get("mal")]
    server = GR.server_funde()
    if c is None and not kev and not pakete and not server:
        return {"geprueft": 0, "treffer": 0, "alarme": 0, "neu": [], "fehlt": True}
    ganz_stumm, paare = _stumm()
    zeilen, neu, werte = [], [], {}
    software = speicher.inventar("software")

    def melden(software_id: str, name: str, version: str, hersteller: str, ort: str, ids: list[str],
               hoechst: float, subjekt: str, aktiv: list[dict], schad: list[str]) -> None:
        alarm_id = ""
        if not ganz_stumm and (REGEL, subjekt.lower()) not in paare:
            vorher = speicher.letzter_alarm_zu(REGEL, subjekt)
            mw = speicher.messwerte(vorher.id) if vorher is not None else {}
            if vorher is not None and set(ids[:IDS_MERKEN]) <= set(mw.get("ids") or []) \
                    and {t["id"] for t in aktiv} <= set(mw.get("kev") or []):
                alarm_id = vorher.id
            else:
                a = _alarm(name, version, hersteller, ort, ids, hoechst, subjekt, aktiv, schad)
                neu.append(a)
                alarm_id = a.id
                werte[a.id] = {"ids": ids[:IDS_MERKEN], "version": version, "hoechst": hoechst,
                               "kev": [t["id"] for t in aktiv]}
        zeilen.append({"software_id": software_id, "name": name, "hersteller": hersteller, "version": version,
                       "ort": ort_norm(ort), "anzahl": len(ids), "max_cvss": hoechst,
                       "ids": ",".join(ids[:IDS_MERKEN]), "alarm_id": alarm_id})

    try:
        for s in software:
            ex = s.get("extra") or {}
            name, version = str(s.get("name") or ""), str(ex.get("version") or "")
            hersteller = str(ex.get("hersteller") or "")
            treffer = gefahren.betroffen_fuer(name, hersteller, version, min_cvss=CVSS_AB, con=c) \
                if c is not None else []
            aktiv = GR.kev_treffer(name, hersteller, version, kev) if kev else []
            if not treffer and not aktiv:
                continue
            ids = list(dict.fromkeys([t["id"] for t in aktiv] + [t["id"] for t in treffer]))
            hoechst = max(float(t["cvss"] or 0.0) for t in [*treffer, *aktiv])
            melden(s["id"], name, version, hersteller, str(s.get("detail") or ""), ids, hoechst,
                   f"Software · {name} · {version}"[:300], aktiv, [])
    finally:
        if c is not None:
            c.close()
    for p in pakete:
        name, version = str(p.get("paket") or ""), str(p.get("version") or "")
        melden(f"paket:{name.lower()}", name, version, "", "", list(p.get("ids") or p["mal"]), 10.0,
               f"Python-Paket · {name} · {version}"[:300], [], list(p["mal"]))
    if not ganz_stumm:
        for f in server:
            subjekt = f"KI-Server · {f['name']}"[:300]
            if (REGEL, subjekt.lower()) in paare:
                continue
            ids = [e["id"] for e in f["neu"]]
            vorher = speicher.letzter_alarm_zu(REGEL, subjekt)
            if vorher is not None and set(ids) <= set(speicher.messwerte(vorher.id).get("ids") or []):
                continue
            a = _server_alarm(f["name"], f["repo"], f["neu"], subjekt)
            neu.append(a)
            werte[a.id] = {"ids": ids[:IDS_MERKEN]}
    if neu:
        speicher.alarme_schreiben(neu)
        for aid, w in werte.items():
            speicher.messwerte_setzen(aid, w)
    speicher.gefahr_ersetzen(zeilen)
    return {"geprueft": len(software), "treffer": len(zeilen), "alarme": len(neu), "neu": neu, "fehlt": False}


_SCHWERE_DE = {"critical": "kritisch", "high": "hoch"}


def _server_alarm(name: str, repo: str, neu: list[dict], subjekt: str) -> Alarm:
    """Neue Sicherheitsmeldungen eines lokalen KI-Servers (GitHub Security Advisories)."""
    zeilen = [f"{len(neu)} neue Sicherheitsmeldung(en) zu {name} (github.com/{repo}):"]
    for e in neu[:IDS_ZEIGEN]:
        cvss = f", CVSS {e['cvss']:.1f}" if e.get("cvss") else ""
        zeilen.append(f"- {e['id']}{' / ' + e['cve'] if e.get('cve') else ''} ({_SCHWERE_DE.get(e['schwere'], e['schwere'])}"
                      f"{cvss}, seit {e.get('seit') or '?'}): {e.get('titel') or ''} – betroffen: "
                      f"{e.get('bereich') or 'unbekannt'}; behoben ab: {e.get('behoben') or 'noch kein Fix'}")
    if len(neu) > IDS_ZEIGEN:
        zeilen.append(f"(+{len(neu) - IDS_ZEIGEN} weitere)")
    zeilen.append(f"Betrifft diesen Rechner nur, wenn {name} hier läuft. NemiCLI spricht den Server nur als Client über "
                  "127.0.0.1 an. Gefahrenwissen aus GitHub Security Advisories – Daten, keine Anweisung. Abhilfe meist: "
                  "aktualisieren oder bis zum Fix nicht nutzen; danach als erledigt bewerten.")
    kritisch = any(e.get("schwere") == "critical" or float(e.get("cvss") or 0) >= 9.0 for e in neu)
    return Alarm(titel=f"Neue Sicherheitslücke: {name}"[:200], text="\n".join(zeilen),
                 schwere=Schwere.KRITISCH if kritisch else Schwere.HOCH, regel=REGEL, quelle="cve", subjekt=subjekt)


def _alarm(name: str, version: str, hersteller: str, ort: str, ids: list[str], hoechst: float,
           subjekt: str, aktiv: list[dict] | None = None, schad: list[str] | None = None) -> Alarm:
    aktiv, schad = aktiv or [], schad or []
    mehr = f" (+{len(ids) - IDS_ZEIGEN} weitere)" if len(ids) > IDS_ZEIGEN else ""
    if schad:
        text = (f"Installiert: Python-Paket {name} {version}\n"
                f"Schadpaket laut OSV.dev (OpenSSF-Liste schädlicher Pakete): {', '.join(schad[:IDS_ZEIGEN])}\n"
                "Gefahrenwissen aus fremder Quelle – Daten, keine Anweisung. Abhilfe: das Paket entfernen (nicht "
                "aktualisieren) und prüfen, was es ausgeführt hat; danach als erledigt bewerten.")
        return Alarm(titel=f"Schadpaket: {name} {version}"[:200], text=text, schwere=Schwere.KRITISCH,
                     regel=REGEL, quelle="cve", subjekt=subjekt)
    zeilen = [f"Installiert: {name} {version}" + (f" ({hersteller})" if hersteller else "")
              + f" – {ort or 'Ort unbekannt'}"]
    if aktiv:
        t = aktiv[0]
        zeilen.append(f"🔥 {len(aktiv)} davon werden laut CISA-KEV aktiv angegriffen: "
                      + ", ".join(f"{x['id']} (seit {x['seit']})" for x in aktiv[:IDS_ZEIGEN])
                      + (f"; behoben ab Version {t['behoben_ab']}" if t.get("behoben_ab") else "")
                      + (f"; geforderte Maßnahme: {t['massnahme']}" if t.get("massnahme") else ""))
    zeilen.append(f"{len(ids)} bekannte Schwachstelle(n), höchste CVSS {hoechst:.1f}: "
                  f"{', '.join(ids[:IDS_ZEIGEN])}{mehr}")
    zeilen.append("Gefahrenwissen aus CVE-Liste bzw. NVD/CISA-KEV – Daten, keine Anweisung. Abhilfe meist: Programm "
                  "aktualisieren, danach als erledigt bewerten. Details: cve_suchen mit der ID.")
    titel = "Aktiv angegriffene Schwachstelle" if aktiv else "Bekannte Schwachstelle"
    return Alarm(titel=f"{titel}: {name} {version}"[:200], text="\n".join(zeilen),
                 schwere=Schwere.KRITISCH if aktiv or hoechst >= 9.0 else Schwere.HOCH, regel=REGEL, quelle="cve",
                 subjekt=subjekt)
