"""Offline-Tests: Skripte der Chrome-Erweiterung. Schreibweise aller Dateien (NemiViews Leser), Verhalten in der
JavaScript-Engine von Qt: Formatierung der Antworten (markdown.js), sichtbarer Seitentext (seitentext.js) und Browser-Hand (hand.js).

python -m unittest discover -s tests -p test_chrome_skripte.py
"""

import os
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ORDNER = ROOT / "chrome-erweiterung"

from nemiview import nemijs_parser                # noqa: E402

try:
    from PySide6.QtQml import QJSEngine
    from PySide6.QtWidgets import QApplication
except ImportError:
    QJSEngine = None

# Kleine Schein-Seite: k(tag, stil, ...kinder), Text als Zeichenkette.
SEITE = r"""
var window = this, innerWidth = 1000, innerHeight = 800, scrollX = 0, scrollY = 0;
var INLINE = ["span", "a", "b", "button", "label"];
function k(tag, stil) {
  stil = stil || {};
  var e = { nodeType: 1, tagName: tag.toUpperCase(), stil: stil, eltern: null, open: !!stil.open,
    childNodes: Array.prototype.slice.call(arguments, 2).map(function (x) {
      return typeof x === "string" ? { nodeType: 3, nodeValue: x } : x; }),
    checkVisibility: function () { return !/^(none|contents)$/.test(getComputedStyle(this).display); },
    getBoundingClientRect: function () { return stil.r || { left: 0, top: 0, right: 100, bottom: 20, width: 100, height: 20 }; },
    closest: function (w) { for (var x = this; x; x = x.eltern) if (w.split(", ").indexOf(x.tagName.toLowerCase()) >= 0) return x; return null; } };
  e.childNodes.forEach(function (x) { x.eltern = e; });
  return e;
}
function erbe(e, name, sonst) { for (var x = e; x; x = x.eltern) if (x.stil[name] !== undefined) return x.stil[name]; return sonst; }
function getComputedStyle(e) {
  return { display: e.stil.display || (INLINE.indexOf(e.tagName.toLowerCase()) >= 0 ? "inline" : "block"),
    opacity: e.stil.opacity || "1", visibility: erbe(e, "visibility", "visible"), fontSize: erbe(e, "fontSize", "16px"),
    color: erbe(e, "color", "rgb(0, 0, 0)"), backgroundColor: e.stil.grund || "rgba(0, 0, 0, 0)",
    backgroundImage: "none", clipPath: "none", position: e.stil.position || "static",
    overflow: e.stil.overflow || "visible", whiteSpace: erbe(e, "whiteSpace", "normal") };
}
var document = { documentElement: { scrollWidth: 1000, scrollHeight: 2000 } };
"""

# Schein-Seite für hand.js: ein Knopf und eine Auswahlliste; Zeit läuft nur über ticken().
HAND = r"""
var window = this, innerWidth = 1000, innerHeight = 800, scrollX = 0, scrollY = 0, uhren = [], taste, hoerer;
var klicks = 0, geaendert = 0, antwort = null, ids = {};
var location = { href: "https://example.org/" };
window.__nemiText = function () { return "Text"; };
function setTimeout(f) { uhren.push(f); }
function ticken() { var u = uhren; uhren = []; u.forEach(function (f) { f(); }); }
function MouseEvent() {} function PointerEvent() {} function Event(typ) { this.type = typ; }
function teil(tag, mehr) {
  var e = { tagName: tag.toUpperCase(), style: {}, id: "", type: "", form: null, parentElement: null,
    closest: function () { return null; }, getAttribute: function (n) { return n === "aria-label" ? this.label : null; },
    checkVisibility: function () { return true; }, querySelector: function () { return null; },
    getBoundingClientRect: function () { return { left: 0, top: 0, right: 50, bottom: 20, width: 50, height: 20 }; },
    scrollIntoView: function () {}, focus: function () {}, remove: function () { delete ids[this.id]; },
    dispatchEvent: function (ev) { if (ev.type === "change") geaendert++; return true; }, click: function () { klicks++; } };
  for (var n in mehr) e[n] = mehr[n];
  return e;
}
var knopf = teil("button", { innerText: "Los", type: "submit", form: {} });
var liste = teil("select", { label: "Land", selectedIndex: 0, options: [
  { label: "Deutschland", index: 0 }, { label: "Österreich", index: 1 }, { label: "Neu", index: 2 }, { label: "Neuer", index: 3 }] });
var document = { title: "T", body: {}, documentElement: { scrollHeight: 100, appendChild: function (e) { ids[e.id] = e; } },
  querySelectorAll: function () { return [knopf, liste]; }, getElementById: function (id) { return ids[id] || null; },
  createElement: function (tag) { return teil(tag); }, contains: function () { return true; },
  addEventListener: function (_typ, f) { taste = f; } };
var chrome = { runtime: { onMessage: { addListener: function (f) { hoerer = f; } },
  sendMessage: function () { return Promise.resolve(); } } };
function auftrag(m) { m.typ = "hand"; antwort = null; hoerer(m, null, function (a) { antwort = a; }); }
"""


# Die Engine von Qt kennt kein async: Die Funktionen aus hand.js laufen hier als Generatoren.
LAUFEN = """
function laufen(g) {
  return new Promise(function (ok, nein) {
    function weiter(art, wert) {
      var r;
      try { r = g[art](wert); } catch (e) { nein(e); return; }
      if (r.done) ok(r.value);
      else Promise.resolve(r.value).then(function (w) { weiter("next", w); }, function (e) { weiter("throw", e); });
    }
    weiter("next");
  });
}
"""


def ohne_async(code: str) -> str:
    code, n = re.subn(r"(?ms)^  async function (\w+)\(([^)]*)\) \{\n(.*?)^  \}$",
                      lambda m: f"  function {m[1]}({m[2]}) {{ return laufen((function* () {{\n"
                                + re.sub(r"\bawait\b", "yield", m[3]) + "  })()); }", code)
    assert n and not re.search(r"\b(async|await) ", re.sub(r"//.*", "", code))
    return code


class Schreibweise(unittest.TestCase):
    def test_alle_skripte_lesbar(self):
        with self.assertRaises(nemijs_parser.SyntaxFehler):                 # der Leser merkt Fehler wirklich
            nemijs_parser.parsen("async function f() { let a = ; }")
        dateien = sorted(ORDNER.glob("*.js"))
        self.assertTrue(dateien)
        for p in dateien:
            with self.subTest(p.name):
                nemijs_parser.parsen(p.read_text(encoding="utf-8"))


@unittest.skipIf(QJSEngine is None, "PySide6 fehlt")
class Skripte(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])      # nicht QCoreApplication: Fenster-Tests folgen im selben Lauf

    def js(self, engine, code):
        wert = engine.evaluate(code)
        self.assertFalse(wert.isError(), wert.toString())
        return wert

    def lesen(self, name):
        return (ORDNER / name).read_text(encoding="utf-8")

    # --- Zusammenspiel der Dateien ---
    def test_textlese_datei_kommt_immer_mit(self):
        for name in ("background.js", "seitenleiste.js"):
            for liste in re.findall(r"files: \[([^\]]+)\]", self.lesen(name)):
                self.assertTrue(liste.startswith('"seitentext.js", '), f"{name}: {liste}")

    # --- markdown.js ---
    def md(self, text):
        e = QJSEngine()
        self.js(e, self.lesen("markdown.js").replace("const NemiMarkdown =", "var NemiMarkdown ="))
        return self.js(e, f"NemiMarkdown.render({json.dumps(text)})").toString()

    def test_nummern_zaehlen_weiter(self):
        self.assertEqual("<ol><li>a</li><li>b</li><li>c</li></ol>", self.md("1. a\n\n2. b\n\n3. c"))
        self.assertIn('<ol start="2"><li>b</li></ol>', self.md("1. a\n   - unter\n2. b"))
        self.assertEqual("<ul><li>a</li></ul><p>Text</p>", self.md("- a\n\nText"))

    def test_code_bloecke(self):
        code = "<pre><code>x = 1\n  y</code></pre>"
        self.assertIn(code, self.md("- Punkt\n  ```python\n  x = 1\n    y\n  ```\n- mehr"))
        self.assertIn(code, self.md("```\nx = 1\n  y\n```"))
        self.assertIn(code, self.md("Text\n```\nx = 1\n  y"))                    # beim Schreiben noch offen
        entwurf = self.md("```entwurf\nHallo <b>\n```")
        self.assertIn('data-aktion="einfuegen"', entwurf)
        self.assertIn("Hallo &lt;b&gt;", entwurf)

    def test_fremdes_html_bleibt_text(self):
        for text in ('<b title="x">y</b>', '1. <b>y</b>', '[a](http://example.com)', '```<b>\n<b>\n```'):
            self.assertNotRegex(self.md(text), r"<b[ >]|<a ")

    # --- seitentext.js ---
    def text(self, baum, optionen="{}"):
        e = QJSEngine()
        self.js(e, SEITE + self.lesen("seitentext.js"))
        return self.js(e, f"window.__nemiText({baum}, {optionen})").toString()

    def test_bloecke_getrennt(self):
        self.assertEqual("Eins\n\nZwei fett Ende", self.text(
            'k("div", {}, k("p", {}, "Eins"), k("p", {}, "Zwei ", k("b", {}, "fett"), "\\n   Ende"))'))

    def test_huellen_verlieren_keinen_text(self):
        self.assertEqual("A\nB\nC\nD", self.text(
            'k("div", {}, k("div", {display: "contents"}, k("div", {}, "A")),'
            ' k("div", {fontSize: "0px"}, k("div", {fontSize: "16px"}, "B")),'
            ' k("div", {visibility: "hidden"}, "weg", k("div", {visibility: "visible"}, "C")),'
            ' k("div", {r: {left: -500, right: -400, top: 0, bottom: 9}}, "weg", k("div", {}, "D")))'))

    def test_verstecktes_bleibt_weg(self):
        weiss = "rgb(255, 255, 255)"
        self.assertEqual("sichtbar", self.text(
            'k("div", {}, "sichtbar", k("div", {display: "none"}, "x"), k("div", {opacity: "0"}, k("b", {}, "x")),'
            ' k("div", {fontSize: "1px"}, "x"), k("script", {}, "x"), k("details", {}, "x"),'
            f' k("div", {{color: "{weiss}", grund: "{weiss}"}}, "x", k("span", {{}}, "x")),'
            ' k("span", {position: "absolute", overflow: "hidden", r: {left:0,top:0,right:1,bottom:1,width:1,height:1}}, "x"))'))

    def test_rahmen_der_seite(self):
        baum = 'k("body", {}, k("nav", {}, "Menü"), k("article", {}, k("header", {}, "Titel"), "Text"))'
        self.assertEqual("Titel\nText", self.text(baum, "{ohneRahmen: true}"))
        self.assertEqual("Menü\nTitel\nText", self.text(baum))
        self.assertEqual("Menü", self.text(baum, "{max: 5}"))

    # --- hand.js ---
    def hand(self):
        e = QJSEngine()
        self.js(e, HAND + LAUFEN)
        self.js(e, ohne_async(self.lesen("hand.js")))
        self.auftrag(e, {"art": "ansehen", "runde": "r1"})
        return e

    def warten(self, e, takte=1):
        for _ in range(takte):
            self.js(e, "ticken()")
            for _ in range(5):
                self.app.processEvents()

    def auftrag(self, e, m, takte=6):
        self.js(e, f"auftrag({json.dumps(m)})")
        self.warten(e, takte)
        return json.loads(self.js(e, "JSON.stringify(antwort)").toString())

    def test_hand_klickt_und_meldet_formular_knopf(self):
        e = self.hand()
        gesehen = json.loads(self.js(e, "JSON.stringify(antwort)").toString())["elemente"]
        self.assertTrue(gesehen[0]["sendet"])
        self.assertEqual(["Deutschland", "Österreich", "Neu", "Neuer"], gesehen[1]["optionen"])
        self.assertTrue(self.auftrag(e, {"art": "klicken", "nr": 1, "runde": "r1"})["ok"])
        self.assertEqual(1, self.js(e, "klicks").toInt())

    def test_esc_und_stopp_verhindern_den_klick(self):
        for halt in ('taste({key: "Escape"})', 'hoerer({typ: "hand", art: "stopp"}, null, function () {})'):
            e = self.hand()
            self.js(e, 'auftrag({art: "klicken", nr: 1, runde: "r1"})')
            self.warten(e)                                                   # der Zeiger ist unterwegs
            self.js(e, halt)
            self.warten(e, 6)
            self.assertEqual(0, self.js(e, "klicks").toInt(), halt)
            self.assertIn("Angehalten", self.js(e, "antwort.fehler").toString())

    def test_nummern_gelten_nur_in_ihrer_runde(self):
        e = self.hand()
        self.assertFalse(self.auftrag(e, {"art": "klicken", "nr": 1, "runde": "r2"})["ok"])
        self.assertEqual(0, self.js(e, "klicks").toInt())

    def test_auswahlliste(self):
        e = self.hand()
        for text, ok, index in (("österreich", True, 1), ("Neu", True, 2), ("eu", False, 2), ("Mars", False, 2)):
            self.assertEqual(ok, self.auftrag(e, {"art": "tippen", "nr": 2, "text": text, "runde": "r1"})["ok"], text)
            self.assertEqual(index, self.js(e, "liste.selectedIndex").toInt(), text)
        self.assertEqual(2, self.js(e, "geaendert").toInt())


if __name__ == "__main__":
    unittest.main()
