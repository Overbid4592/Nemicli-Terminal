// NemiCLI – sichtbarer Text der Seite, gemeinsam für content.js und hand.js. Läuft durch die echte Seite: Blöcke
// bekommen eigene Zeilen, und was kein Mensch sieht (ausgeblendet, winzig, Schrift in Hintergrundfarbe, außerhalb
// der Seite), bleibt weg – sonst könnte eine Seite versteckten Text an die KI schmuggeln.

window.__nemiText = window.__nemiText || function (wurzel, { ohneRahmen = false, max = 40000 } = {}) {
  const NIE = new Set(["script", "style", "noscript", "template", "svg", "textarea", "select", "iframe", "object", "canvas"]);
  const RAND = new Set(["nav", "header", "footer"]);
  const breit = Math.max(document.documentElement.scrollWidth, innerWidth);
  const hoch = Math.max(document.documentElement.scrollHeight, innerHeight);
  const teile = [];
  let laenge = 0;
  let ende = "\n";                                  // letztes Zeichen; anfangs kein Leerraum nötig

  function dazu(t) {
    if (!t) return;
    teile.push(t);
    laenge += t.length;
    ende = t[t.length - 1];
  }
  function text(t, roh) {
    if (!roh) {
      t = t.replace(/\s+/g, " ");
      if (/\s/.test(ende)) t = t.replace(/^ /, "");
    }
    dazu(t);
  }
  const zeile = () => { if (ende !== "\n") dazu("\n"); };

  function ausserhalb(el) {
    const r = el.getBoundingClientRect();
    return r.right + scrollX < -50 || r.bottom + scrollY < -50 || r.left + scrollX > breit + 50 || r.top + scrollY > hoch + 50;
  }

  // tarn: Hintergrundfarbe, auf der gleichfarbige Schrift unsichtbar ist (vererbt sich an Kinder ohne eigenen Grund)
  function lauf(el, tarn) {
    if (laenge >= max) return;
    const tag = el.tagName.toLowerCase();
    if (NIE.has(tag)) return;
    if (ohneRahmen && RAND.has(tag) && !el.closest("article, main")) return;
    if (tag === "br") { dazu("\n"); return; }
    const s = getComputedStyle(el);
    const ohneKasten = s.display === "contents";    // hat selbst keinen Kasten, die Kinder sind trotzdem zu sehen
    if (s.display === "none" || parseFloat(s.opacity) === 0) return;
    if (!ohneKasten && !el.checkVisibility()) return;
    if (/inset\(\s*(50%|100%)/.test(s.clipPath || "")) return;
    if (/^(absolute|fixed)$/.test(s.position) && s.overflow !== "visible") {
      const r = el.getBoundingClientRect();
      if (r.width <= 1 || r.height <= 1) return;    // auf einen Punkt zugeschnitten
    }
    const grund = s.backgroundColor;
    if (s.backgroundImage && s.backgroundImage !== "none") tarn = null;
    else if (grund && grund !== "transparent" && grund !== "rgba(0, 0, 0, 0)") tarn = s.color === grund ? grund : null;
    const eigener = s.visibility === "visible" && parseFloat(s.fontSize) >= 2 && !(tarn && s.color === tarn)
      && (ohneKasten || !ausserhalb(el));
    const roh = /^(pre|break-spaces)/.test(s.whiteSpace || "");
    const zelle = s.display === "table-cell";
    const block = !ohneKasten && !zelle && !/^(inline|ruby)/.test(s.display);
    if (block) zeile();
    const zu = tag === "details" && !el.open;
    for (const kind of el.childNodes) {
      if (laenge >= max) break;
      if (kind.nodeType === 3) { if (eigener && !zu) text(kind.nodeValue, roh); }
      else if (kind.nodeType === 1 && !(zu && kind.tagName.toLowerCase() !== "summary")) lauf(kind, tarn);
    }
    if (zelle && ende !== "\n") dazu("\t");
    if (block) { zeile(); if (/^(p|h[1-6])$/.test(tag)) dazu("\n"); }
  }

  if (wurzel) lauf(wurzel, null);
  return teile.join("").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, max);
};
