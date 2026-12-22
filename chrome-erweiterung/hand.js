// NemiCLI – Browser-Hand: wird von der Seitenleiste bei Bedarf in den offenen Tab eingespielt.
// Nummeriert, was man auf der Seite bedienen kann, und klickt oder tippt auf Auftrag – die Sitzung hat den Nutzer
// vorher gefragt. Passwort- und Zahlungsfelder fasst sie nie an; Werte aus Feldern liest sie nicht.

if (!window.__nemiHand) {
  window.__nemiHand = true;

  const karte = new Map();                     // Nr -> Element der zuletzt gesehenen Liste
  let karteRunde = "";                         // Chat-Runde, zu der die Liste gehört
  let stopps = 0;                              // zählt Esc/Stopp; eine Aktion von davor macht nicht weiter
  const MAX_ELEMENTE = 120;
  const MAX_TEXT = 5000;
  const AUSWAHL = [
    "a[href]", "button", "input:not([type=hidden])", "textarea", "select", "summary",
    "[contenteditable='']", "[contenteditable='true']", "[role=button]", "[role=link]", "[role=tab]",
    "[role=menuitem]", "[role=checkbox]", "[role=radio]", "[role=switch]", "[role=option]", "[role=combobox]",
    "[role=textbox]", "[role=searchbox]",
  ].join(", ");
  const GESPERRT = /passw|kennwort|kreditkarte|kartennummer|card.?num|cc-?(num|csc|exp)|cvc|cvv|iban|security.?code|sicherheitscode|\bpin\b|\btan\b|one-time-code/i;
  const TEXTARTEN = ["text", "search", "email", "url", "tel", "number", ""];
  const EIGEN = "nemi-hand";

  const kurz = (t, n = 80) => {
    t = String(t || "").replace(/\s+/g, " ").trim();
    return t.length > n ? t.slice(0, n - 1) + "…" : t;
  };
  const warte = (ms) => new Promise((ok) => setTimeout(ok, ms));

  function feldBeschriftung(el) {
    const teile = [];
    if (el.id) {
      const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (l) teile.push(l.innerText);
    }
    const umschliesst = el.closest("label");
    if (umschliesst) teile.push(umschliesst.innerText);
    const verweis = el.getAttribute("aria-labelledby");
    if (verweis) verweis.split(/\s+/).forEach((id) => { const z = document.getElementById(id); if (z) teile.push(z.innerText); });
    teile.push(el.getAttribute("aria-label"), el.placeholder, el.title);
    const text = kurz([...new Set(teile.map((t) => kurz(t)).filter(Boolean))].join(" · "));
    return text || kurz(el.name);                 // technischer Name nur, wenn nichts Lesbares da ist
  }

  function beschriftung(el) {
    const art = artVon(el);
    const option = (el.getAttribute("role") || "").toLowerCase() === "option";
    if (art === "feld" || (art === "auswahl" && !option)) return feldBeschriftung(el);
    const bild = el.querySelector && el.querySelector("img[alt]");
    return kurz(el.innerText || el.getAttribute("aria-label") || el.title || el.value || (bild && bild.alt) || "");
  }

  function artVon(el) {
    const tag = el.tagName.toLowerCase();
    const rolle = (el.getAttribute("role") || "").toLowerCase();
    const typ = (el.type || "").toLowerCase();
    if (tag === "a" || rolle === "link") return "link";
    if (["checkbox", "radio"].includes(typ) || ["checkbox", "radio", "switch"].includes(rolle)) return "haken";
    if (tag === "textarea" || (tag === "input" && TEXTARTEN.includes(typ))) return "feld";   // auch Suchfelder mit Vorschlägen
    if (tag === "select" || rolle === "combobox" || rolle === "option") return "auswahl";
    if (el.isContentEditable || ["textbox", "searchbox"].includes(rolle)) return "feld";
    if (tag === "input") return TEXTARTEN.includes(typ) || typ === "password" ? "feld"
      : ["submit", "button", "reset", "image"].includes(typ) ? "knopf" : "anderes";
    if (rolle === "tab") return "reiter";
    if (rolle === "menuitem") return "menue";
    return "knopf";
  }

  function gesperrt(el) {
    const tag = el.tagName.toLowerCase();
    if (tag === "input" && (el.type || "").toLowerCase() === "password") return true;
    if (!["input", "textarea", "select"].includes(tag) && !el.isContentEditable) return false;
    return GESPERRT.test([el.getAttribute("autocomplete"), el.name, el.id, el.getAttribute("aria-label"),
                          el.placeholder, feldBeschriftung(el)].join(" "));
  }

  function sichtbar(el) {
    if (el.closest("#" + EIGEN + "-banner, #" + EIGEN + "-zeiger, #" + EIGEN + "-rahmen")) return false;
    if (el.disabled || el.getAttribute("aria-hidden") === "true" || el.getAttribute("aria-disabled") === "true") return false;
    if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  }

  const imBild = (r) => r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;

  function seitenText() {
    const t = window.__nemiText(document.body, { max: 200000 });      // seitentext.js
    if (t.length <= MAX_TEXT) return t;
    const hoehe = Math.max(document.documentElement.scrollHeight, 1);
    const start = Math.max(0, Math.floor(t.length * (scrollY / hoehe)) - 500);   // ungefähr dort, wo man ist
    return (start > 0 ? "… " : "") + t.slice(start, start + MAX_TEXT) + (start + MAX_TEXT < t.length ? " …" : "");
  }

  // Schickt dieser Knopf ein Formular ab? Dann wird immer einzeln gefragt, egal was draufsteht.
  const schickt = (el) => !!el.form && ["submit", "image"].includes((el.type || "").toLowerCase());

  const moeglich = (el) => [...el.options].filter((o) => !o.disabled && kurz(o.label));

  function ansehen(runde) {
    karte.clear();
    karteRunde = runde;
    const alle = [...document.querySelectorAll(AUSWAHL)].filter(sichtbar);
    const drin = new Set();
    const elemente = [];
    let mehr = false;
    for (const el of alle) {
      if (artVon(el) === "anderes" || (el.type || "").toLowerCase() === "file") continue;
      const eltern = el.parentElement && el.parentElement.closest(AUSWAHL);
      if (eltern && drin.has(eltern)) continue;              // Knopf im Link o. ä.: das äußere zählt
      const r = el.getBoundingClientRect();
      if (!imBild(r)) { if (r.top >= innerHeight) mehr = true; continue; }
      if (elemente.length >= MAX_ELEMENTE) { mehr = true; break; }
      drin.add(el);
      const nr = elemente.length + 1;
      karte.set(nr, el);
      const sperre = gesperrt(el);
      const e = { nr, art: artVon(el), text: beschriftung(el), gesperrt: sperre };
      if (e.art === "link" && el.href) {
        try { const u = new URL(el.href); e.ziel = kurz(u.host + u.pathname, 60); } catch (_) {}
      }
      if (schickt(el)) e.sendet = true;
      if (el.tagName.toLowerCase() === "select" && !sperre) e.optionen = moeglich(el).slice(0, 40).map((o) => kurz(o.label, 40));
      if (e.art === "haken") e.an = el.checked === true || el.getAttribute("aria-checked") === "true";
      elemente.push(e);
    }
    return { ok: true, url: location.href, titel: document.title, text: seitenText(), elemente, mehr };
  }

  // --- Zeiger, Rahmen, Banner (Farben aus der Seitenleiste) ---
  let farben = { a: "#ff7a45", b: "#ffb547" };

  function eigenes(id, css) {
    let el = document.getElementById(id);
    if (!el) {
      el = document.createElement("div");
      el.id = id;
      el.style.cssText = css;
      document.documentElement.appendChild(el);
    }
    return el;
  }

  function banner() {
    const b = eigenes(EIGEN + "-banner",
      "position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:2147483647;pointer-events:none;" +
      "padding:6px 16px;border-radius:999px;font:600 13px Segoe UI,system-ui,sans-serif;color:#fff;" +
      "box-shadow:0 6px 22px rgba(0,0,0,.35)");
    b.style.background = `linear-gradient(135deg, ${farben.a}, ${farben.b})`;
    b.textContent = "🐈 NemiCLI bedient diese Seite · Esc hält an";
  }

  async function zeigeAuf(el) {
    el.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
    await warte(60);
    const r = el.getBoundingClientRect();
    const rahmen = eigenes(EIGEN + "-rahmen",
      "position:fixed;z-index:2147483646;pointer-events:none;border-radius:8px;transition:all .25s ease");
    rahmen.style.left = r.left - 4 + "px";
    rahmen.style.top = r.top - 4 + "px";
    rahmen.style.width = r.width + 8 + "px";
    rahmen.style.height = r.height + 8 + "px";
    rahmen.style.border = `2px solid ${farben.a}`;
    rahmen.style.boxShadow = `0 0 0 3px ${farben.b}55, 0 0 18px ${farben.a}`;
    rahmen.style.display = "block";
    const zeiger = eigenes(EIGEN + "-zeiger",
      "position:fixed;z-index:2147483647;pointer-events:none;width:18px;height:18px;margin:-9px 0 0 -9px;" +
      "border-radius:50%;border:2px solid #fff;opacity:.75;transition:left .45s ease, top .45s ease;left:50vw;top:50vh");
    zeiger.style.background = farben.a;
    zeiger.style.boxShadow = `0 0 14px ${farben.a}, 0 0 4px rgba(0,0,0,.5)`;
    zeiger.style.display = "block";
    zeiger.style.left = r.left + r.width / 2 + "px";
    zeiger.style.top = r.top + r.height / 2 + "px";
    await warte(480);
  }

  function frei() {
    for (const teil of ["rahmen", "zeiger"]) {
      const el = document.getElementById(EIGEN + "-" + teil);
      if (el) el.style.display = "none";
    }
  }

  function aufraeumen() {
    for (const teil of ["rahmen", "zeiger", "banner"]) document.getElementById(EIGEN + "-" + teil)?.remove();
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.getElementById(EIGEN + "-banner")) {
      stopps++;
      chrome.runtime.sendMessage({ typ: "hand-stopp" }).catch(() => {});
    }
  }, true);

  // --- Aktionen ---
  function ziel(nr, runde) {
    const el = runde === karteRunde ? karte.get(Number(nr)) : null;
    if (!el || !document.contains(el)) throw new Error(`Nr. ${nr} gibt es auf dieser Seite nicht mehr – erst ansehen.`);
    if (gesperrt(el)) throw new Error("Passwort- und Zahlungsfelder fasst die Browser-Hand nicht an.");
    return el;
  }

  function nichtGestoppt(vorher) {
    if (vorher !== stopps) { frei(); throw new Error("Angehalten – nichts mehr ausgeführt."); }
  }

  async function klicken(nr, runde) {
    const vorher = stopps;
    const el = ziel(nr, runde);
    await zeigeAuf(el);
    nichtGestoppt(vorher);
    const text = beschriftung(el);
    if (el.tagName.toLowerCase() === "a" && el.target === "_blank" && /^https:/i.test(el.href)) {
      location.assign(el.href);                // im selben Tab bleiben, damit die Hand weiter sieht
      return `geklickt: „${text}“`;
    }
    const r = el.getBoundingClientRect();
    const opt = { bubbles: true, cancelable: true, view: window, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    el.dispatchEvent(new PointerEvent("pointerdown", opt));
    el.dispatchEvent(new MouseEvent("mousedown", opt));
    if (typeof el.focus === "function") el.focus({ preventScroll: true });
    el.dispatchEvent(new PointerEvent("pointerup", opt));
    el.dispatchEvent(new MouseEvent("mouseup", opt));
    el.click();
    return `geklickt: „${text}“`;
  }

  function auswaehlen(el, text) {
    const gesucht = kurz(text).toLowerCase();
    const alle = moeglich(el);
    const teil = alle.filter((o) => kurz(o.label).toLowerCase().includes(gesucht));
    const o = alle.find((x) => kurz(x.label).toLowerCase() === gesucht) || (teil.length === 1 ? teil[0] : null);
    if (!o) throw new Error(`„${kurz(text)}“ ` + (teil.length ? "passt auf mehrere Einträge." : "steht nicht in der Auswahlliste."));
    el.selectedIndex = o.index;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return `in „${feldBeschriftung(el)}“ gewählt: „${kurz(o.label)}“`;
  }

  async function tippen(nr, text, enter, runde) {
    const vorher = stopps;
    const el = ziel(nr, runde);
    const liste = el.tagName.toLowerCase() === "select";
    if (artVon(el) !== "feld" && !liste) throw new Error(`Nr. ${nr} ist kein Eingabefeld.`);
    await zeigeAuf(el);
    nichtGestoppt(vorher);
    if (liste) return auswaehlen(el, text);
    el.focus({ preventScroll: true });
    if (el.isContentEditable) {
      document.execCommand("selectAll", false, null);
      if (!document.execCommand("insertText", false, text)) el.textContent = text;
    } else {
      const proto = el.tagName.toLowerCase() === "textarea" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, "value").set.call(el, text);   // so merken es auch React & Co.
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    if (enter) {
      await warte(150);
      nichtGestoppt(vorher);
      const opt = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true };
      const weiter = el.dispatchEvent(new KeyboardEvent("keydown", opt));
      el.dispatchEvent(new KeyboardEvent("keypress", opt));
      el.dispatchEvent(new KeyboardEvent("keyup", opt));
      if (weiter && el.form) {
        if (typeof el.form.requestSubmit === "function") el.form.requestSubmit(); else el.form.submit();
      }
    }
    return `getippt in „${feldBeschriftung(el)}“` + (enter ? " und abgeschickt" : "");
  }

  function scrollen(richtung) {
    const wurzel = document.scrollingElement || document.documentElement;
    if (richtung === "oben") wurzel.scrollTo({ top: 0, behavior: "instant" });
    else if (richtung === "unten") wurzel.scrollTo({ top: wurzel.scrollHeight, behavior: "instant" });
    else wurzel.scrollBy({ top: (richtung === "hoch" ? -1 : 1) * innerHeight * 0.85, behavior: "instant" });
    return `gescrollt (${richtung})`;
  }

  async function ausfuehren(msg) {
    if (msg.farben && /^#[0-9a-f]{3,8}$/i.test(msg.farben.a || "") && /^#[0-9a-f]{3,8}$/i.test(msg.farben.b || "")) {
      farben = msg.farben;
    }
    if (msg.art === "stopp") { stopps++; frei(); return { ok: true }; }
    if (msg.art === "aufraeumen") { aufraeumen(); return { ok: true }; }
    if (msg.art === "frei") { frei(); return { ok: true }; }
    banner();
    if (msg.art === "ansehen") return ansehen(msg.runde);
    if (msg.art === "zeigen") { await zeigeAuf(ziel(msg.nr, msg.runde)); return { ok: true }; }
    let getan;
    if (msg.art === "klicken") getan = await klicken(msg.nr, msg.runde);
    else if (msg.art === "tippen") getan = await tippen(msg.nr, String(msg.text || ""), !!msg.enter, msg.runde);
    else if (msg.art === "scrollen") getan = scrollen(msg.richtung || "runter");
    else throw new Error("Unbekannte Aktion.");
    frei();
    return { ok: true, getan };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, antworten) => {
    if (!msg || msg.typ !== "hand") return false;
    ausfuehren(msg).then(antworten, (e) => antworten({ ok: false, fehler: e && e.message ? e.message : String(e) }));
    return true;
  });
}
