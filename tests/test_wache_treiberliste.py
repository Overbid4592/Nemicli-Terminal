"""Treiberliste der Wache: Abgleich nur über Prüfsummen, Ampel, Alarm und Verhalten bei unbrauchbarer Liste."""

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
for _d in ("core", "tools", "ui"):
    sys.path.insert(0, str(WURZEL / _d))

from wache import speicher as S                         # noqa: E402
from wache import systemstand as SY                     # noqa: E402
from wache import treiberliste as T                     # noqa: E402
from wache import vollscan as VS                        # noqa: E402


class Mitgeliefert(unittest.TestCase):
    def test_listen_unveraendert_und_nur_pruefsummen(self):
        with mock.patch.object(T, "_geladen", None):
            summen = T.laden()
        self.assertEqual((319, 1918), (len(summen[T.BOESARTIG]), len(summen[T.LUECKE])))
        self.assertFalse(summen[T.BOESARTIG] & summen[T.LUECKE])
        for liste in summen.values():
            for x in liste:
                self.assertRegex(x, r"\A[0-9a-f]{64}\Z")

    def test_lizenz_liegt_bei_und_kommt_in_die_exe(self):
        self.assertIn("Apache License", (T.DATEN / "LIZENZ_LOLDrivers.txt").read_text(encoding="utf-8"))
        self.assertIn('"wache/daten"', (WURZEL / "NemiCLI.spec").read_text(encoding="utf-8"))

    def test_veraenderte_oder_fehlende_liste_wird_nicht_benutzt(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(T, "DATEN", Path(tmp)), \
                mock.patch.object(T, "_geladen", None):
            e = [{"art": "treiber", "name": "a", "pfad": __file__}]
            self.assertIn("nicht nutzbar", T.abgleichen(e)[0])
            for name, _ in T.LISTEN.values():
                (Path(tmp) / name).write_text("0" * 64 + "\n", encoding="ascii")
            self.assertIn("nicht nutzbar", T.abgleichen(e)[0])
            self.assertIn("nicht nutzbar", T.zeile())
            self.assertNotIn("liste", e[0])


class Abgleich(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.o = Path(self.tmp.name)
        self.pfade = {}
        for n in ("eins", "zwei", "drei"):
            p = self.o / f"{n}.sys"; p.write_text(f"Testinhalt {n}", encoding="utf-8"); self.pfade[n] = str(p)
        sha = lambda n: hashlib.sha256(f"Testinhalt {n}".encode()).hexdigest()
        p = mock.patch.object(T, "_geladen", {T.BOESARTIG: frozenset([sha("eins")]), T.LUECKE: frozenset([sha("zwei")])})
        p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(T, "NOCHMAL_NACH_S", 0); p.start(); self.addCleanup(p.stop)
        self.sp = S.Speicher(self.o / "w.db"); self.addCleanup(self.sp.schliessen)

    def _stand(self, *namen, art="treiber"):
        with mock.patch.object(SY, "SAMMLER", [("Treiber", lambda: [
                SY._eintrag(art, n, self.pfade.get(n, str(self.o / f"{n}.sys"))) for n in namen])]):
            return SY.sammeln(lambda p: ("Valid", "Beispiel"))

    def _ampel(self, e, neu=0):
        # Ort ausblenden: der Temp-Ordner des Tests zählte sonst selbst als Grund
        with mock.patch.object(SY, "_nutzerort", return_value=False):
            e["neu"] = neu
            e["ampel"], e["grund"] = SY.ampel(e)
        return e["ampel"]

    def test_ampel_je_liste(self):
        eintraege, fehler = self._stand("eins", "zwei", "drei")
        self.assertEqual([], fehler)
        self.assertEqual([SY.ROT, SY.GELB, SY.GRUEN], [self._ampel(e) for e in eintraege])
        self.assertEqual(SY.GELB, self._ampel(eintraege[1], neu=1))
        self.assertIn(SY.PUNKTE[T.LUECKE][1], eintraege[1]["grund"])

    def test_nur_treiber_werden_verglichen(self):
        eintraege, _ = self._stand("eins", art="dienst")
        self.assertNotIn("liste", eintraege[0])

    def test_unlesbarer_treiber_steht_als_luecke_im_bericht(self):
        eintraege, fehler = self._stand("eins", "fehlt")
        self.assertIn("1 von 2", fehler[0])
        self.assertEqual(T.BOESARTIG, eintraege[0]["liste"])

    def test_kurz_gesperrte_datei_wird_nochmal_gelesen(self):
        from wache import herkunft as H
        echt, erste = H.sha256_datei, []

        def einmal_gesperrt(pfad):
            if not erste:
                erste.append(pfad)
                return ""
            return echt(pfad)

        with mock.patch.object(H, "sha256_datei", einmal_gesperrt):
            eintraege, fehler = self._stand("eins")
        self.assertEqual(([], T.BOESARTIG), (fehler, eintraege[0]["liste"]))

    def test_boesartig_wird_ein_hoher_alarm_einmal(self):
        eintraege, _ = self._stand("eins", "zwei", "drei")
        for e in eintraege:
            self._ampel(e)
        self.assertEqual(1, VS.funde_als_alarme(self.sp, eintraege))
        alarm = self.sp.alarme(status="offen")[0]
        self.assertEqual("HOCH", alarm.schwere.name)
        self.assertIn(SY.PUNKTE[T.BOESARTIG][1], alarm.text)
        self.assertEqual(0, VS.funde_als_alarme(self.sp, eintraege))

    def test_alter_fund_meldet_sich_wenn_er_auf_die_liste_kommt(self):
        eintraege, _ = self._stand("eins")
        alt = dict(eintraege[0], liste="", ampel=SY.ROT, grund="nicht gültig signiert")
        self.assertEqual(1, VS.funde_als_alarme(self.sp, [alt]))
        self.assertEqual(0, VS.funde_als_alarme(self.sp, [alt]))
        self._ampel(eintraege[0])
        self.assertEqual(1, VS.funde_als_alarme(self.sp, eintraege))
        self.assertEqual(0, VS.funde_als_alarme(self.sp, eintraege))


if __name__ == "__main__":
    unittest.main()
