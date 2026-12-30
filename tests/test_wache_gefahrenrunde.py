"""Gefahren-Runde der Wache: aktiv angegriffene Lücken (CISA-KEV über die NVD) und Python-Pakete (OSV.dev),
ausgewertet in CVE-001. Nur synthetische Testdaten, kein Netz.

python -m unittest tests.test_wache_gefahrenrunde
"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "engines", "tools", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from luecken import Luecke                                                    # noqa: E402
from wache import ereignisse as E, gefahrenrunde as GR, inventar as I         # noqa: E402
from wache import motor as M, schwachstellen as SW, speicher as S             # noqa: E402

ORT = r"C:\Program Files\Example Viewer"


def _cve(cid: str, produkt: str = "example_viewer", bis: str = "2.5.0", kev: bool = True, cvss: float = 8.8,
         hersteller: str = "examplevendor") -> dict:
    c = {"id": cid, "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": cvss}}]},
         "configurations": [{"nodes": [{"cpeMatch": [
             {"vulnerable": True, "criteria": f"cpe:2.3:a:{hersteller}:{produkt}:*:*:*:*:*:*:*:*",
              "versionEndExcluding": bis},
             {"vulnerable": True, "criteria": "cpe:2.3:o:examplevendor:example_os:-:*:*:*:*:*:*:*"}]}]}]}
    if kev:
        c.update(cisaExploitAdd="2026-11-20", cisaActionDue="2026-12-11",
                 cisaRequiredAction="Apply mitigations per vendor instructions.", cisaVulnerabilityName="Example RCE")
    return {"cve": c}


def _seite(*cves, gesamt=None) -> dict:
    return {"totalResults": len(cves) if gesamt is None else gesamt, "vulnerabilities": list(cves)}


class _Dateien(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        for name, datei in (("KEV_DATEI", "kev.json"), ("PAKET_DATEI", "pakete.json"), ("STAND_DATEI", "stand.json"),
                            ("SERVER_DATEI", "server.json")):
            p = mock.patch.object(GR, name, tmp / datei)
            p.start()
            self.addCleanup(p.stop)
        self.tmp = tmp


class Nvd(_Dateien):
    def test_seite_lesen(self):
        k = GR.kev_aus_nvd(_seite(_cve("CVE-2026-1000"), _cve("CVE-2026-1001", kev=False)))
        self.assertEqual(["CVE-2026-1000"], list(k))
        e = k["CVE-2026-1000"]
        self.assertEqual(("2026-11-20", 8.8), (e["seit"], e["cvss"]))
        self.assertEqual([["examplevendor", "example_viewer", "*", "", "", "", "2.5.0"]], e["b"])   # nur Anwendungen

    def test_seitenweise_mit_pause(self):
        urls, pausen = [], []
        seiten = [_seite(_cve("CVE-2026-1"), gesamt=2), _seite(_cve("CVE-2026-2"), gesamt=2)]

        def get(url):
            urls.append(url)
            return seiten[len(urls) - 1]
        self.assertEqual({"CVE-2026-1", "CVE-2026-2"}, set(GR.nvd_holen(get, pause=pausen.append)))
        self.assertIn("hasKev", urls[0])
        self.assertIn("startIndex=1", urls[1])
        self.assertEqual([GR.NVD_PAUSE_S], pausen)

    def test_erst_alles_dann_nur_aenderungen(self):
        urls = []

        def get(url):
            urls.append(url)
            return _seite(_cve("CVE-2026-1")) if len(urls) == 1 else _seite(_cve("CVE-2026-2"))
        jetzt = 1_800_000_000.0
        self.assertTrue(GR.kev_aktualisieren(get, jetzt, pause=lambda s: None)["voll"])
        erg = GR.kev_aktualisieren(get, jetzt + 86_400, pause=lambda s: None)
        self.assertEqual((False, 2, 1), (erg["voll"], erg["cves"], erg["neu"]))
        self.assertNotIn("lastModStartDate", urls[0])
        self.assertIn("lastModStartDate", urls[1])
        self.assertEqual({"CVE-2026-1", "CVE-2026-2"}, set(GR.kev_laden()))

    def test_nach_voll_tagen_wieder_alles(self):
        jetzt = 1_800_000_000.0
        GR.kev_aktualisieren(lambda u: _seite(_cve("CVE-2026-1")), jetzt, pause=lambda s: None)
        erg = GR.kev_aktualisieren(lambda u: _seite(_cve("CVE-2026-9")), jetzt + (GR.VOLL_TAGE + 1) * 86_400,
                                   pause=lambda s: None)
        self.assertTrue(erg["voll"])
        self.assertEqual({"CVE-2026-9"}, set(GR.kev_laden()))      # gestrichene Lücke verschwindet

    def test_leere_antwort_behaelt_alten_stand(self):
        jetzt = 1_800_000_000.0
        GR.kev_aktualisieren(lambda u: _seite(_cve("CVE-2026-1")), jetzt, pause=lambda s: None)
        with self.assertRaises(ValueError):
            GR.kev_aktualisieren(lambda u: _seite(), jetzt + 40 * 86_400, pause=lambda s: None)
        self.assertEqual({"CVE-2026-1"}, set(GR.kev_laden()))


class Abgleich(unittest.TestCase):
    def test_passt(self):
        self.assertTrue(GR.passt("Example Viewer 2.1 (x64)", "ExampleVendor Inc.", "examplevendor", "example_viewer"))
        self.assertTrue(GR.passt("Notepad++ (64-bit x64)", "Notepad++ Team", "notepad-plus-plus", "notepad\\+\\+"))
        self.assertTrue(GR.passt("Google Chrome", "Google LLC", "google", "chrome"))
        self.assertFalse(GR.passt("Chrome Remote Desktop Host", "Google LLC", "google", "chrome"))
        self.assertFalse(GR.passt("Example Viewer", "Someone Else", "othervendor", "example_viewer"))
        self.assertFalse(GR.passt("Visual C++ Runtime", "Microsoft Corporation", "microsoft", "exchange_server"))

    def test_im_bereich(self):
        b = lambda **k: ["h", "p", k.get("genau", "*"), k.get("ab_i", ""), k.get("ab_e", ""), k.get("bis_i", ""),
                         k.get("bis_e", "")]
        self.assertTrue(GR.im_bereich("2.1.0", b(bis_e="2.5.0")))
        self.assertFalse(GR.im_bereich("2.5", b(bis_e="2.5.0")))
        self.assertTrue(GR.im_bereich("2.5.0", b(bis_i="2.5.0")))
        self.assertFalse(GR.im_bereich("1.9", b(ab_i="2.0", bis_e="3.0")))
        self.assertFalse(GR.im_bereich("2.0", b(ab_e="2.0", bis_e="3.0")))
        self.assertTrue(GR.im_bereich("86.0.1", b(genau="86.0.1")))
        self.assertFalse(GR.im_bereich("2.1", b()))                          # „alle Versionen“: zu unsicher
        self.assertFalse(GR.im_bereich("2.1", b(ab_i="1.0")))                # ohne obere Grenze
        self.assertFalse(GR.im_bereich("Build A", b(bis_e="3.0")))           # keine Versionsnummer

    def test_treffer_neueste_zuerst(self):
        kev = {**GR.kev_aus_nvd(_seite(_cve("CVE-2026-1"), _cve("CVE-2026-2", bis="2.0"))),
               "CVE-2026-3": {**GR.kev_aus_nvd(_seite(_cve("CVE-2026-3")))["CVE-2026-3"], "seit": "2026-11-25"}}
        t = GR.kev_treffer("Example Viewer", "ExampleVendor", "2.1.0", kev)
        self.assertEqual(["CVE-2026-3", "CVE-2026-1"], [x["id"] for x in t])
        self.assertEqual("2.5.0", t[0]["behoben_ab"])


class Pakete(_Dateien):
    def test_schadpaket_getrennt(self):
        def pruefen(pakete):
            return {"beispielpaket": [Luecke("MAL-2026-1", schadcode=True)],
                    "anderes": [Luecke("GHSA-xxxx", cve="CVE-2026-5")]}
        erg = GR.pakete_pruefen(pruefen, pakete={"beispielpaket": "1.0", "anderes": "2.0", "sauber": "3.0"})
        self.assertEqual({"geprueft": 3, "luecken": 2, "schadpakete": 1}, erg)
        funde = {f["paket"]: f for f in GR.paket_funde()}
        self.assertEqual(["MAL-2026-1"], funde["beispielpaket"]["mal"])
        self.assertEqual(["CVE-2026-5"], funde["anderes"]["ids"])


class Runde(_Dateien):
    def test_einmal_am_tag_und_teilfehler(self):
        jetzt = 1_800_000_000.0

        def osv_kaputt(pakete):
            raise OSError("nicht erreichbar")
        with mock.patch.object(GR, "pakete_installiert", return_value={"x": "1"}):
            erg = GR.runde(lambda u: _seite(_cve("CVE-2026-1")), osv_kaputt, jetzt, pause=lambda s: None)
            self.assertEqual(1, erg["kev"]["cves"])
            self.assertIn("Pakete/OSV", erg["fehler"][0])
            self.assertEqual({}, GR.runde(lambda u: _seite(), osv_kaputt, jetzt + 600))    # nicht fällig
            # nach VERSUCH_S nur, was gescheitert ist
            erg = GR.runde(lambda u: [], lambda p: {}, jetzt + GR.VERSUCH_S, pause=lambda s: None)
            self.assertEqual({"zeit", "fehler", "pakete", "server"}, set(erg))
            self.assertEqual([], erg["fehler"])
            self.assertFalse(GR.faellig(jetzt + 3 * GR.VERSUCH_S))
            self.assertTrue(GR.faellig(jetzt + GR.TAKT_S))
        self.assertIn("1 aktiv angegriffene Lücken", GR.stand_zeile())

    def test_fehlschlag_wartet_eine_stunde(self):
        jetzt = 1_800_000_000.0

        def kaputt(_):
            raise OSError("weg")
        erg = GR.runde(kaputt, kaputt, jetzt, pause=lambda s: None)
        self.assertEqual(3, len(erg["fehler"]))                             # KEV, Pakete, KI-Server
        self.assertFalse(GR.faellig(jetzt + 600))
        self.assertTrue(GR.faellig(jetzt + GR.VERSUCH_S))
        self.assertIn("noch nicht gelaufen", GR.stand_zeile())


def _ghsa(gid: str, schwere: str = "high", cvss: float = 7.5, **k) -> dict:
    a = {"ghsa_id": gid, "severity": schwere, "cvss": {"score": cvss}, "summary": "Beispiel-Lücke\nzweite Zeile",
         "published_at": "2026-12-01T10:00:00Z", "cve_id": None, "withdrawn_at": None,
         "vulnerabilities": [{"vulnerable_version_range": "<= 1.2.0", "patched_versions": "1.2.1"}]}
    a.update(k)
    return a


def _github(*advisories):
    return lambda url: list(advisories)


class KiServer(_Dateien):
    def test_lesen(self):
        (e,) = GR.ghsa_aus_github([_ghsa("GHSA-aaaa-bbbb-cccc"), _ghsa("GHSA-zzzz-zzzz-zzzz", withdrawn_at="2026-12-02"),
                                   {"ghsa_id": "kaputt"}])
        self.assertEqual(("GHSA-aaaa-bbbb-cccc", "high", 7.5, "<= 1.2.0", "1.2.1", "2026-12-01"),
                         (e["id"], e["schwere"], e["cvss"], e["bereich"], e["behoben"], e["seit"]))
        self.assertNotIn("\n", e["titel"])                                  # Steuerzeichen aus fremder Quelle raus

    def test_erst_basis_dann_nur_neues(self):
        alt = _ghsa("GHSA-0000-0000-0001")
        erg = GR.server_aktualisieren(_github(alt), 1.0)
        self.assertEqual((len(GR.KI_SERVER), 0), (erg["programme"], erg["neu"]))
        self.assertEqual([], GR.server_funde())                              # schon Bekanntes meldet nichts
        neu, leicht = _ghsa("GHSA-0000-0000-0002", "critical", 9.8), _ghsa("GHSA-0000-0000-0003", "low", 2.0)
        erg = GR.server_aktualisieren(_github(alt, neu, leicht), 2.0)
        self.assertEqual(len(GR.KI_SERVER), erg["neu"])
        f = GR.server_funde()
        self.assertEqual({"KoboldCpp", "text-generation-webui"}, {x["name"] for x in f})
        self.assertEqual(["GHSA-0000-0000-0002"], [e["id"] for e in f[0]["neu"]])

    def test_fehlerantwort_wird_keine_basis(self):
        with self.assertRaises(OSError):
            GR.server_aktualisieren(lambda url: {"message": "API rate limit exceeded"}, 1.0)
        GR.server_aktualisieren(_github(_ghsa("GHSA-0000-0000-0001")), 2.0)
        self.assertEqual([], GR.server_funde())                              # Basis erst beim ersten echten Abruf


class InCve001(_Dateien):
    def setUp(self):
        super().setUp()
        st = mock.patch.object(SW, "_stumm", return_value=(False, set()))
        st.start()
        self.addCleanup(st.stop)
        self.sp = S.Speicher(self.tmp / "w.db")
        self.addCleanup(self.sp.schliessen)
        self.sp.inventar_abgleichen([
            I.Eintrag(I.SOFTWARE, "Example Viewer 2.1 (x64)", ORT, version="2.1.0", hersteller="ExampleVendor Inc."),
            I.Eintrag(I.SOFTWARE, "Example Viewer Neu", r"C:\Tools\Neu", version="3.0", hersteller="ExampleVendor"),
            I.Eintrag(I.PROZESS, "viewer.exe", ORT + r"\viewer.exe")])
        GR.kev_aktualisieren(lambda u: _seite(_cve("CVE-2026-1", cvss=5.0)), 1_800_000_000.0, pause=lambda s: None)
        self.ohne_liste = self.tmp / "keine.db"

    def alarme(self):
        return [a for a in self.sp.alarme(100) if a.regel == SW.REGEL]

    def test_kev_ohne_cve_liste_und_ohne_cvss_grenze(self):
        erg = SW.pruefen(self.sp, db=self.ohne_liste)
        self.assertEqual((False, 1, 1), (erg["fehlt"], erg["treffer"], erg["alarme"]))
        (a,) = self.alarme()
        self.assertEqual(E.Schwere.KRITISCH, a.schwere)
        self.assertTrue(a.titel.startswith("Aktiv angegriffene Schwachstelle: Example Viewer 2.1"))
        self.assertIn("🔥 1 davon werden laut CISA-KEV aktiv angegriffen: CVE-2026-1 (seit 2026-11-20)", a.text)
        self.assertIn("behoben ab Version 2.5.0", a.text)
        self.assertEqual(ORT.lower() + "\\", self.sp.gefahr_liste()[0]["ort"])
        self.assertIn(ORT.lower() + "\\", self.sp.gefahr_orte())           # erhöhte Aufmerksamkeit: nicht lernen
        self.assertEqual(0, SW.pruefen(self.sp, db=self.ohne_liste)["alarme"])   # gleicher Stand: kein neuer

    def test_hinweis_markiert_aktiv_angegriffen(self):
        SW.pruefen(self.sp, db=self.ohne_liste)
        (z,) = SW.hinweise(self.sp, NS(exe=ORT + r"\viewer.exe"))
        self.assertIn("🔥 aktiv angegriffen laut CISA-KEV: CVE-2026-1", z)

    def test_schadpaket_wird_alarm(self):
        GR.pakete_pruefen(lambda p: {"beispielpaket": [Luecke("MAL-2026-1", schadcode=True)]},
                          pakete={"beispielpaket": "1.0"})
        SW.pruefen(self.sp, db=self.ohne_liste)
        schad = [a for a in self.alarme() if a.titel.startswith("Schadpaket")]
        self.assertEqual(1, len(schad))
        self.assertEqual((E.Schwere.KRITISCH, "Python-Paket · beispielpaket · 1.0"), (schad[0].schwere, schad[0].subjekt))
        self.assertIn("entfernen (nicht aktualisieren)", schad[0].text)

    def test_neue_server_meldung_wird_alarm(self):
        GR.server_aktualisieren(_github(), 1.0)
        GR.server_aktualisieren(_github(_ghsa("GHSA-0000-0000-0009", "critical", 9.8)), 2.0)
        SW.pruefen(self.sp, db=self.ohne_liste)
        server = [a for a in self.alarme() if a.titel.startswith("Neue Sicherheitslücke")]
        self.assertEqual({"Neue Sicherheitslücke: KoboldCpp", "Neue Sicherheitslücke: text-generation-webui"},
                         {a.titel for a in server})
        a = next(a for a in server if a.subjekt == "KI-Server · KoboldCpp")
        self.assertEqual(E.Schwere.KRITISCH, a.schwere)
        self.assertIn("GHSA-0000-0000-0009 (kritisch, CVSS 9.8, seit 2026-12-01)", a.text)
        self.assertIn("behoben ab: 1.2.1", a.text)
        vorher = len(self.alarme())
        SW.pruefen(self.sp, db=self.ohne_liste)
        self.assertEqual(vorher, len(self.alarme()))                         # gleicher Stand: kein neuer Alarm

    def test_nichts_da(self):
        GR.KEV_DATEI.unlink()
        self.assertTrue(SW.pruefen(self.sp, db=self.ohne_liste)["fehlt"])


class Motor(unittest.TestCase):
    def test_einstellung_aus(self):
        with mock.patch.object(GR, "runde") as r:
            self.assertEqual({}, M.Motor._gefahrenrunde(NS(e={"gefahrenrunde": False})))
        r.assert_not_called()


if __name__ == "__main__":
    unittest.main()
