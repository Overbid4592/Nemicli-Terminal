// NemiCLI – Seitenleiste: Chat mit der laufenden Sitzung (wie /gui im Modus „Chat“).
// Spricht nur mit http://127.0.0.1:<port>, Schlüssel aus den Einstellungen (X-Nemi-Key).

const $ = (id) => document.getElementById(id);
const STANDARD_PORT = 9000;
const FOTO_BREITE = 1600;                       // Bildschirmfoto wird darauf verkleinert
const BILDPFAD = /[A-Za-z]:\\[^\n"<>|*?]+?\.(?:png|jpe?g|webp)/gi;

const kugel = { info: null, urls: {} };    // Kugel-Bilder (Denk-Bild beim Nachdenken): Stand aus /zustand
const profil = { stand: null, url: "" };    // Profilbild der Persönlichkeit

const zustand = {
  persona: "NemiCLI", beschaeftigt: false, woanders: false, seite: false, foto: null, getrennt: false,
  verlaufKennung: "", ki: null, karte: null, fortschritt: null, tippen: null, aktion: "", modell: "",
};

// --- Verbindung -------------------------------------------------------------
async function einstellungen() {
  const s = await chrome.storage.local.get({ port: STANDARD_PORT, key: "" });
  return { port: Number(s.port) || STANDARD_PORT, key: String(s.key || "") };
}

// Wie in background.js: erst prüfen, dass wirklich NemiCLI antwortet (HMAC über eine Zufallszahl),
// dann Schlüssel und Seiteninhalt senden.
let geprueft = { port: 0, bis: 0 };

async function echtesNemi(port, key) {
  if (geprueft.port === port && Date.now() < geprueft.bis) return;
  const zufall = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  let antwort;
  try {
    antwort = await (await fetch(`http://127.0.0.1:${port}/hallo?nonce=${zufall}`)).json();
  } catch (e) {
    throw new Error("nicht-erreichbar");
  }
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(`nemicli:${zufall}`)));
  const soll = Array.from(sig, (b) => b.toString(16).padStart(2, "0")).join("");
  if (!antwort || antwort.beweis !== soll) throw new Error("falscher-partner");
  geprueft = { port, bis: Date.now() + 60000 };
}

async function anfrage(pfad, daten = {}) {
  const { port, key } = await einstellungen();
  if (!key) throw new Error("ohne-schluessel");
  await echtesNemi(port, key);
  let r;
  try {
    r = await fetch(`http://127.0.0.1:${port}${pfad}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Nemi-Key": key },
      body: JSON.stringify(daten),
    });
  } catch (e) {
    throw new Error("nicht-erreichbar");
  }
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    throw new Error(j.fehler || `Fehler ${r.status}`);
  }
  return r;
}

// Fehlercodes aus anfrage() als lesbarer Text für Zeilen im Chat.
const FEHLER_TEXTE = {
  "ohne-schluessel": "Noch kein Schlüssel eingetragen – in NemiCLI /chrome tippen und ihn in den Einstellungen eintragen.",
  "nicht-erreichbar": "NemiCLI ist nicht erreichbar (läuft nicht oder anderer Port).",
  "falscher-partner": "Auf diesem Port antwortet nicht NemiCLI – es wurde nichts gesendet.",
};
function fehlerText(e) {
  const m = String((e && e.message) || e);
  return Object.hasOwn(FEHLER_TEXTE, m) ? FEHLER_TEXTE[m] : m;
}

// Verbindungsfehler: Port und Schlüssel gleich hier eintragen (statt über die Optionsseite).
const EINRICHTEN = {
  "ohne-schluessel": ["Einmal verbinden", "Tippe in NemiCLI /chrome – dort stehen Port und Schlüssel. Trag sie hier ein."],
  "nicht-erreichbar": ["NemiCLI läuft nicht", "Starte NemiCLI und versuch es nochmal – oder prüf den Port (/chrome zeigt ihn)."],
  "falscher-partner": ["Port oder Schlüssel stimmen nicht", "Auf diesem Port antwortet nicht NemiCLI oder der Schlüssel ist falsch – es wurde nichts gesendet. Vergleich mit /chrome."],
};

async function hinweis(fehler) {
  const box = $("hinweis");
  zustand.getrennt = !!fehler;
  lageZeigen();
  if (!fehler) { box.hidden = true; box.textContent = ""; return; }
  if (!box.hidden && box.dataset.fehler === fehler && box.contains(document.activeElement)) return;  // tippt gerade
  box.hidden = false;
  box.dataset.fehler = fehler;
  box.textContent = "";
  if (!Object.hasOwn(EINRICHTEN, fehler)) {
    box.className = "";
    box.append(el("div", "", "⚠ " + fehler));
    const k = el("div", "knoepfe");
    const nochmal = el("button", "knopf", "Nochmal versuchen");
    nochmal.onclick = () => laden();
    k.append(nochmal);
    box.append(k);
    return;
  }
  const [titel, text] = EINRICHTEN[fehler];
  box.className = "einrichten";
  const s = await einstellungen();
  const port = el("input");
  port.type = "number"; port.min = "1"; port.max = "65535"; port.value = s.port;
  const key = el("input");
  key.type = "password"; key.autocomplete = "off"; key.placeholder = "aus /chrome kopieren"; key.value = s.key;
  const status = el("span", "status");
  const verbinden = el("button", "knopf haupt", "Verbinden");
  const nochmal = el("button", "knopf", "Nochmal versuchen");
  verbinden.onclick = async () => {
    await chrome.storage.local.set({ port: Number(port.value) || STANDARD_PORT, key: key.value.trim() });
    geprueft = { port: 0, bis: 0 };
    status.textContent = "prüfe …";
    await laden();
    if (!$("hinweis").hidden) status.textContent = "✗ " + (EINRICHTEN[$("hinweis").dataset.fehler] || [fehlerText(fehler)])[0];
  };
  nochmal.onclick = () => laden();
  key.onkeydown = (e) => { if (e.key === "Enter") verbinden.onclick(); };
  const k = el("div", "knoepfe");
  k.append(verbinden, nochmal, status);
  box.append(el("div", "titel", titel), el("div", "dim", text),
             el("label", "", "Port"), port, el("label", "", "Schlüssel"), key, k);
}

// --- Anzeige-Bausteine -----------------------------------------------------
function el(tag, klasse, text) {
  const e = document.createElement(tag);
  if (klasse) e.className = klasse;
  if (text !== undefined) e.textContent = text;
  return e;
}

function amEnde() {
  const c = $("chat");
  return c.scrollHeight - c.scrollTop - c.clientHeight < 80;
}

// Unten bleiben, solange man unten ist: Nur eigenes Hochscrollen löst den Chat vom Ende; wächst Inhalt
// später (Text im nächsten Bild-Takt, nachladende Bilder), zieht er mit.
let unten = true;
let letzterTop = 0;
$("chat").addEventListener("scroll", () => {
  const c = $("chat");
  if (amEnde()) unten = true;
  else if (c.scrollTop < letzterTop) unten = false;
  letzterTop = c.scrollTop;
});

function nachUnten() {
  const c = $("chat");
  c.scrollTop = c.scrollHeight;
  unten = true;
}

function hinzu(knoten, immerRunter = false) {
  const runter = immerRunter || unten;
  $("leer").hidden = true;
  $("chat").append(knoten);
  if (runter) nachUnten();
  return knoten;
}

function nutzerBlase(text, fotoUrl) {
  const zeile = el("div", "nutzer");
  const blase = el("div", "blase");
  const teile = String(text).match(/^([\s\S]*?)\n((?:📄|📸)[^\n]*)$/);
  blase.textContent = teile ? teile[1] : String(text);
  if (teile) blase.append(el("span", "anhang", teile[2]));
  if (fotoUrl) { const img = el("img", "foto"); img.src = fotoUrl; blase.append(img); }
  zeile.append(blase);
  return hinzu(zeile, true);
}

function kiBlock() {
  tippenAus();
  const block = el("div", "ki");
  block.append(portraet("klein"));
  const inhalt = el("div", "inhalt");
  inhalt.append(el("div", "name", zustand.persona));
  const text = el("div", "text");
  inhalt.append(text);
  block.append(inhalt);
  block._roh = "";
  block._text = text;
  block._inhalt = inhalt;
  hinzu(block);
  return block;
}

function kiSetzen(block, roh) {
  block._roh = roh;
  if (block._malen) return;
  block._malen = requestAnimationFrame(() => {
    block._malen = 0;
    block._text.innerHTML = NemiMarkdown.render(block._roh);
    if (unten) nachUnten();
  });
}

function kiFertig(block) {
  if (!block._roh.trim()) return;
  const w = el("div", "werkzeuge");
  const kopieren = el("button", "", "⧉ Kopieren");
  kopieren.onclick = async () => {
    await navigator.clipboard.writeText(block._roh);
    kopieren.textContent = "✓ Kopiert";
    setTimeout(() => (kopieren.textContent = "⧉ Kopieren"), 1500);
  };
  w.append(kopieren);
  block._inhalt.append(w);
}

function zeile(text, art = "") { return hinzu(el("div", "zeile " + art, text)); }

function tippenAn() {
  if (zustand.tippen) return;
  const t = el("div", "ki");
  t.append(portraet("klein"));
  const punkte = el("div", "tippen");
  punkte.append(el("i"), el("i"), el("i"));
  t.append(punkte);
  zustand.tippen = hinzu(t);
}
function tippenAus() { if (zustand.tippen) { zustand.tippen.remove(); zustand.tippen = null; } }

const bildUrls = new Set();              // ObjectURLs der Bilder im Chat; frei beim Neuzeichnen des Verlaufs

async function bilderZeigen(text, ziel) {
  const pfade = [...new Set(String(text || "").match(BILDPFAD) || [])];
  for (const pfad of pfade) {
    try {
      const r = await anfrage("/bild", { pfad });
      const blob = await r.blob();
      if (!ziel.isConnected) return;           // Verlauf inzwischen neu gezeichnet
      const url = URL.createObjectURL(blob);
      bildUrls.add(url);
      const img = el("img");
      img.src = url;
      img.title = pfad;
      img.onclick = () => window.open(url, "_blank");
      img.onload = () => { if (unten) nachUnten(); };
      ziel.append(img);
    } catch (_) { /* Bild außerhalb der Bilder-Ordner oder weg */ }
  }
}

// --- Porträt, Farben, Lage -------------------------------------------------
// Profilbild im Glut-Ring (Kopf, Startbild, neben ihren Antworten); beim Nachdenken zeigt der Kopf ihr
// Denk-Bild der Kugel. Ohne Bild: Anfangsbuchstabe auf dem Farbverlauf.
function portraet(art) {
  const p = el("div", "portraet " + art);
  p.append(el("span", "buchstabe", zustand.persona.slice(0, 1).toUpperCase()));
  return p;
}

async function bildUrl(pfad, daten) {
  const r = await anfrage(pfad, daten);
  return URL.createObjectURL(await r.blob());
}

async function profilSetzen(stand) {
  if (stand === profil.stand) return;
  profil.stand = stand;
  if (profil.url) URL.revokeObjectURL(profil.url);
  profil.url = "";
  if (stand) { try { profil.url = await bildUrl("/profilbild"); } catch (_) {} }
  if (profil.url) document.documentElement.style.setProperty("--bild", `url("${profil.url}")`);
  else document.documentElement.style.removeProperty("--bild");
  document.body.classList.toggle("mit-bild", !!profil.url);
  await kugelZeigen();
}

async function kugelSetzen(info) {
  if (kugel.info && (!info || info.stand !== kugel.info.stand)) {
    Object.values(kugel.urls).forEach((u) => URL.revokeObjectURL(u));
    kugel.urls = {};
  }
  kugel.info = info || null;
  await kugelZeigen();
}

async function kugelZeigen() {
  const k = kugel.info;
  const kopf = $("kopfbild");
  if (!(k && k.denkt && zustand.beschaeftigt)) { kopf.style.removeProperty("--bild"); return; }
  try {
    if (!(k.denkt in kugel.urls)) kugel.urls[k.denkt] = await bildUrl("/kugelbild", { stimmung: k.denkt });
    if (zustand.beschaeftigt) kopf.style.setProperty("--bild", `url("${kugel.urls[k.denkt]}")`);
  } catch (_) {
    kopf.style.removeProperty("--bild");
  }
}

// Farbschema von NemiCLI (wie /gui); gemerkt, damit die Leiste beim nächsten Öffnen gleich richtig aussieht.
function farbenSetzen(farben, hell) {
  if (!farben || typeof farben !== "object") return;
  const wurzel = document.documentElement.style;
  for (const [name, wert] of Object.entries(farben)) {
    if (/^#[0-9a-f]{3,8}$/i.test(String(wert))) wurzel.setProperty("--" + name.replace(/_/g, "-"), wert);
  }
  document.documentElement.style.colorScheme = hell ? "light" : "dark";
}

function welle() {
  const kopf = $("kopfbild");
  kopf.classList.remove("welle");
  void kopf.offsetWidth;                            // Animation neu starten
  kopf.classList.add("welle");
}

let punkte = 1;
setInterval(() => { if (zustand.beschaeftigt && !zustand.aktion) { punkte = punkte % 3 + 1; lageZeigen(); } }, 420);

function lageZeigen() {
  const text = zustand.getrennt ? "nicht verbunden"
    : zustand.beschaeftigt ? (zustand.aktion ? "⚙ " + zustand.aktion : "denkt nach" + ".".repeat(punkte))
    : zustand.woanders ? "arbeitet gerade in NemiCLI …"
    : "ist für dich da";
  $("lage-text").textContent = text;
  document.body.classList.toggle("getrennt", zustand.getrennt);
}

// --- Verlauf ---------------------------------------------------------------
function verlaufZeigen(eintraege) {
  const chat = $("chat");
  [...chat.children].forEach((k) => { if (k.id !== "leer") k.remove(); });
  bildUrls.forEach((u) => URL.revokeObjectURL(u));
  bildUrls.clear();
  zustand.ki = zustand.karte = zustand.fortschritt = zustand.tippen = null;
  $("leer").hidden = eintraege.length > 0;
  for (const e of eintraege) {
    if (e.rolle === "nutzer") nutzerBlase(e.text);
    else if (e.rolle === "ki") {          // sofort zeichnen, damit der Sprung ans Ende die volle Höhe kennt
      const b = kiBlock();
      b._roh = String(e.text);
      b._text.innerHTML = NemiMarkdown.render(b._roh);
      kiFertig(b);
    }
    else if (e.rolle === "aktion") zeile("⚙ " + String(e.text).split("\n")[0]);
    else if (e.rolle === "werkzeug") {
      const ziel = el("div", "bilder");
      hinzu(ziel);
      bilderZeigen(e.text, ziel);
    }
  }
  nachUnten();
  requestAnimationFrame(nachUnten);
}

function zustandSetzen(z) {
  zustand.persona = z.persona || "NemiCLI";
  $("persona").textContent = zustand.persona;
  $("persona").title = `${z.model || "—"}  ·  Chat #${z.chat ?? "?"}`;
  $("leer-titel").textContent = `Hallo, hier ist ${zustand.persona}`;
  document.querySelectorAll(".portraet .buchstabe").forEach((b) => (b.textContent = zustand.persona.slice(0, 1).toUpperCase()));
  $("feld").placeholder = `Frag ${zustand.persona} …`;
  zustand.woanders = !!z.beschaeftigt;
  if (z.farben) {
    farbenSetzen(z.farben, z.hell);
    chrome.storage.local.set({ farben: z.farben, hell: !!z.hell });
  }
  knoepfe();
  profilSetzen(z.profil || null);
  kugelSetzen(z.kugel);
  const kennung = JSON.stringify([z.chat, (z.verlauf || []).length]);
  if (kennung !== zustand.verlaufKennung && !zustand.beschaeftigt) {
    zustand.verlaufKennung = kennung;
    verlaufZeigen(z.verlauf || []);
  }
}

async function laden() {
  try {
    const r = await anfrage("/zustand");
    hinweis(null);
    zustandSetzen(await r.json());
  } catch (e) {
    hinweis(e.message);
  }
}

// --- Anhänge ---------------------------------------------------------------
async function aktiverTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab) throw new Error("Kein aktiver Tab.");
  return tab;
}

// Hinweis, wenn Chrome auf dieser Seite weder Lesen noch Bildschirmfoto erlaubt.
// Ohne Adresse (Chrome nennt sie dort nicht immer) verrät es die Fehlermeldung.
function gesperrt(url, fehler = "") {
  url = String(url || "");
  if (/^file:/i.test(url)) {
    return "Für Dateien auf dem PC: chrome://extensions → NemiCLI → Details → „Zugriff auf Datei-URLs zulassen“ anschalten.";
  }
  if (/activeTab|cannot be scripted|Cannot access a chrome|chrome:\/\//i.test(String(fehler))
      || /^(chrome|chrome-extension|chrome-search|chrome-untrusted|edge|about|devtools|view-source):/i.test(url)
      || /^https:\/\/(chromewebstore\.google\.com|chrome\.google\.com\/webstore)/i.test(url)) {
    return "Chrome erlaubt das auf seinen eigenen Seiten nicht (Neuer Tab, chrome://…, Web Store). Auf einer normalen Webseite geht es.";
  }
  return "";
}

// Hat jemand in Chrome den Websitezugriff auf „Bei Klick“ gestellt, einmal nachfragen.
async function seitenzugriff() {
  const alle = { origins: ["<all_urls>"] };
  if (await chrome.permissions.contains(alle)) return;
  if (!(await chrome.permissions.request(alle).catch(() => false))) {
    throw new Error("Ohne Zugriff auf Seiten geht das nicht. chrome://extensions → NemiCLI → Details → "
                    + "Websitezugriff: „Auf allen Websites“.");
  }
}

// Nachricht ans Seiten-Skript; fehlt es (es wird erst bei Bedarf eingespielt), wird es eingespritzt.
async function anSeite(tab, msg) {
  try {
    return await chrome.tabs.sendMessage(tab.id, msg);
  } catch (_) {
    try {
      await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["seitentext.js", "content.js"] });
    } catch (e) {
      throw new Error(gesperrt(tab.url, e.message) || "Auf dieser Seite geht das nicht (" + (e.message || e) + ").");
    }
    return await chrome.tabs.sendMessage(tab.id, msg);
  }
}

const seiteLesen = (tab) => anSeite(tab, { typ: "sammeln", auswahl: "" });

// Knöpfe an Entwürfen und Code-Blöcken (markdown.js): Kopieren oder ins Textfeld der Seite.
async function blockAktion(knopf) {
  const block = knopf.closest(".entwurf, .code");
  if (!block) return;
  const text = (block.querySelector(".entwurf-text, code") || block).textContent;
  const vorher = knopf.textContent;
  try {
    if (knopf.dataset.aktion === "einfuegen") {
      await seitenzugriff();
      const r = await anSeite(await aktiverTab(), { typ: "einfuegen", text, senden: false });
      if (!r || !r.ok) throw new Error("Auf der Seite ist kein Textfeld. Klick einmal hinein und versuch es nochmal.");
      knopf.textContent = "✓ Eingefügt";
    } else {
      await navigator.clipboard.writeText(text);
      knopf.textContent = vorher.length > 2 ? "✓ Kopiert" : "✓";
    }
  } catch (e) {
    zeile("⚠ " + fehlerText(e), "warn");
    return;
  }
  setTimeout(() => (knopf.textContent = vorher), 1600);
}

async function fotoMachen(tab = null) {
  await seitenzugriff();
  tab = tab || await aktiverTab();
  let roh;
  try {
    roh = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "jpeg", quality: 85 });
  } catch (e) {
    throw new Error(gesperrt(tab.url, e.message) || e.message || String(e));
  }
  const bild = await createImageBitmap(await (await fetch(roh)).blob());
  const faktor = Math.min(1, FOTO_BREITE / bild.width);
  const leinwand = new OffscreenCanvas(Math.round(bild.width * faktor), Math.round(bild.height * faktor));
  leinwand.getContext("2d").drawImage(bild, 0, 0, leinwand.width, leinwand.height);
  const blob = await leinwand.convertToBlob({ type: "image/jpeg", quality: 0.82 });
  const uri = await new Promise((ok, fehler) => {
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = () => fehler(r.error);
    r.readAsDataURL(blob);
  });
  return { uri, titel: tab.title || "" };
}

function anhaengeZeigen() {
  const box = $("anhaenge");
  box.textContent = "";
  $("seite").classList.toggle("an", zustand.seite);
  $("foto").classList.toggle("an", !!zustand.foto);
  if (zustand.seite) {
    const c = el("div", "chip");
    c.append(el("span", "", "📄 Seite (oder Markierung) wird mitgeschickt"));
    const weg = el("button", "", "✕");
    weg.onclick = () => { zustand.seite = false; anhaengeZeigen(); };
    c.append(weg);
    box.append(c);
  }
  if (zustand.foto) {
    const c = el("div", "chip");
    const img = el("img");
    img.src = zustand.foto.uri;
    c.append(img, el("span", "", zustand.foto.titel || "Bildschirmfoto"));
    const weg = el("button", "", "✕");
    weg.onclick = () => { zustand.foto = null; anhaengeZeigen(); };
    c.append(weg);
    box.append(c);
  }
}

// --- Senden und Ereignisse -------------------------------------------------
function knoepfe() {
  const leer = !$("feld").value.trim();
  $("senden").disabled = !zustand.beschaeftigt && leer;          // während sie antwortet: Stopp
  $("senden").classList.toggle("stopp", zustand.beschaeftigt);
  $("senden").title = zustand.beschaeftigt ? "Anhalten (Esc)" : "Senden (Enter)";
  $("neu").disabled = zustand.beschaeftigt;
  document.querySelectorAll("[data-schnell]").forEach((b) => (b.disabled = zustand.beschaeftigt || zustand.woanders));
  // Glut-Ring dreht schneller: eigene Runde oder NemiCLI arbeitet gerade woanders (Terminal, /gui)
  document.body.classList.toggle("denkt", !!(zustand.beschaeftigt || zustand.woanders));
  lageZeigen();
}

async function stoppen() {
  if (!zustand.beschaeftigt) return;
  handStopp();                              // zuerst: eine angefangene Aktion auf der Seite nicht mehr ausführen
  try { await anfrage("/stopp"); } catch (e) { zeile("⚠ " + fehlerText(e), "warn"); }
}

// --- Browser-Hand ------------------------------------------------------------
// Aufträge kommen im Chat-Strom ({"t": "hand"}); die Sitzung hat Klicken, Tippen, Suchen und Öffnen vorher
// erfragt. Gearbeitet wird in dem Tab, der bei der ersten Aktion einer Runde offen war – auch wenn der Nutzer
// inzwischen einen anderen ansieht. Nach jeder Aktion geht die Seite neu zurück.
let handTab = null;                         // Tab der Hand in dieser Runde
let handRunde = "";                         // Kennung der Runde: Nummern aus einer früheren Liste gelten nicht
let handLauf = 0;                           // zählt Stopps; eine Aktion von davor macht nicht weiter
const NAVIGIERT = new Set(["klicken", "oeffnen", "suchen", "zurueck"]);

function handFarben() {
  const s = getComputedStyle(document.documentElement);
  return { a: s.getPropertyValue("--cyan").trim(), b: s.getPropertyValue("--lila").trim() };
}

async function handTabHolen() {
  if (handTab === null) {
    const tab = await aktiverTab();
    if (handTab === null) handTab = tab.id;
  }
  try {
    return await chrome.tabs.get(handTab);
  } catch (_) {
    handTab = null;
    throw new Error("Der Tab, in dem gearbeitet wurde, ist zu – erst wieder ansehen.");
  }
}

function handStopp() {
  handLauf++;
  if (handTab !== null) anHand(handTab, { art: "stopp" }).catch(() => {});
}

async function anHand(tabId, msg, pruefen = null) {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: () => !!window.__nemiHand });
  if (!r || !r.result) await chrome.scripting.executeScript({ target: { tabId }, files: ["seitentext.js", "hand.js"] });
  if (pruefen) pruefen();
  return await chrome.tabs.sendMessage(tabId, { ...msg, typ: "hand", farben: handFarben(), runde: handRunde });
}

async function warteGeladen(tabId) {
  await new Promise((ok) => setTimeout(ok, 450));
  const ende = Date.now() + 12000;
  while (Date.now() < ende) {
    const tab = await chrome.tabs.get(tabId);
    if (tab.status === "complete") break;
    await new Promise((ok) => setTimeout(ok, 200));
  }
  await new Promise((ok) => setTimeout(ok, 350));          // Seiten, die nach dem Laden noch zeichnen
}

async function handSicht(tabId, mitBild) {
  const tab = await chrome.tabs.get(tabId);
  const sperre = gesperrt(tab.url);
  if (sperre) return { url: tab.url || "", titel: tab.title || "", text: "", elemente: [], hinweis: sperre };
  const sicht = await anHand(tabId, { art: "ansehen" });
  if (mitBild) {
    // Fotografiert wird immer der sichtbare Tab: Der muss davor und danach der Tab der Hand sein.
    const vorn = async () => (await chrome.tabs.get(tabId)).active;
    try {
      const bild = (await vorn()) ? (await fotoMachen(tab)).uri : "";
      if (bild && (await vorn())) sicht.bild = bild;
      else sicht.hinweis = "Kein Bildschirmfoto: Der Nutzer sieht gerade einen anderen Tab an.";
    } catch (_) {}
  }
  return sicht;
}

async function handAusfuehren(a) {
  const lauf = handLauf;
  const pruefen = () => { if (lauf !== handLauf) throw new Error("Angehalten – nichts mehr ausgeführt."); };
  const tab = await handTabHolen();
  await seitenzugriff();
  pruefen();
  let r = { ok: true };
  let laedt = NAVIGIERT.has(a.art) || (a.art === "tippen" && a.enter);
  if (a.art === "oeffnen") {
    if (!String(a.url || "").startsWith("https://")) return { ok: false, fehler: "Nur https-Adressen." };
    await chrome.tabs.update(tab.id, { url: a.url });
    r.getan = "geöffnet";
  } else if (a.art === "suchen") {
    await chrome.search.query({ text: String(a.suche || ""), tabId: tab.id });
    r.getan = "gesucht";
  } else if (a.art === "zurueck") {
    try { await chrome.tabs.goBack(tab.id); r.getan = "zurück"; }
    catch (_) { r = { ok: false, fehler: "Es gibt keine Seite davor." }; }
  } else if (a.art !== "ansehen") {
    const sperre = gesperrt(tab.url);
    if (sperre) return { ok: false, fehler: sperre };
    try {
      r = await anHand(tab.id, a, pruefen);
    } catch (e) {
      // Klick oder Abschicken hat die Seite verlassen, bevor sie antworten konnte: das ist Erfolg.
      if (!(NAVIGIERT.has(a.art) || a.art === "tippen")
          || !/(port|channel)( is)? closed|Receiving end|context invalidated|frame was removed/i.test(String(e.message || e))) throw e;
      r = { ok: true, getan: "ausgeführt – die Seite lädt neu" };
      laedt = true;
    }
  }
  if (laedt && r.ok !== false) await warteGeladen(tab.id);
  const sicht = await handSicht(tab.id, a.art === "ansehen" && a.bild);
  return { ...sicht, ok: r.ok !== false && sicht.ok !== false, getan: r.getan, fehler: r.fehler || sicht.hinweis };
}

async function handEreignis(ev) {
  let ergebnis;
  try {
    ergebnis = await handAusfuehren(ev.aktion || {});
  } catch (e) {
    ergebnis = { ok: false, fehler: fehlerText(e) };
  }
  try { await anfrage("/hand", { id: ev.id, ergebnis }); } catch (_) {}
}

function handZeigen(nr) {
  handTabHolen().then((tab) => anHand(tab.id, { art: "zeigen", nr })).catch(() => {});
}

function handFrei(art = "frei") {
  if (handTab === null) return;
  const tabId = handTab;
  if (art === "aufraeumen") handTab = null;
  anHand(tabId, { art }).catch(() => {});
}

chrome.runtime.onMessage.addListener((msg) => {
  if (msg && msg.typ === "hand-stopp") stoppen();         // Esc auf der Seite, solange die Hand arbeitet
});

function ereignis(ev) {
  switch (ev.t) {
    case "busy":
      if (ev.on) tippenAn(); else tippenAus();
      break;
    case "thinking": {
      if (!zustand.ki) zustand.ki = kiBlock();
      const b = zustand.ki;
      if (!b._gedanken) {
        b._gedanken = el("details", "gedanken");
        b._gedanken.append(el("summary", "", "💭 Gedanken"), el("div"));
        b._inhalt.insertBefore(b._gedanken, b._text);
      }
      b._gedanken.lastChild.textContent += ev.delta || "";
      break;
    }
    case "answer":
      if (!zustand.ki) zustand.ki = kiBlock();
      kiSetzen(zustand.ki, zustand.ki._roh + (ev.delta || ""));
      break;
    case "answer_end": {
      const b = zustand.ki;
      zustand.ki = null;
      if (!b) break;
      welle();
      if (typeof ev.clean === "string") kiSetzen(b, ev.clean);
      else if (ev.clean === null) kiSetzen(b, "");
      requestAnimationFrame(() => {
        if (!b._roh.trim() && !b._gedanken) b.remove();
        else kiFertig(b);
      });
      if (zustand.beschaeftigt) tippenAn();
      break;
    }
    case "hand":
      handEreignis(ev);
      break;
    case "hand_stopp":                       // NemiCLI wartet nicht mehr auf die Aktion
      handStopp();
      break;
    case "action": {
      tippenAus();
      if (ev.hand && ev.hand.nr) handZeigen(ev.hand.nr);
      zustand.aktion = String(ev.desc || "").split("\n")[0];
      lageZeigen();
      const k = el("div", "karte");
      k.append(el("div", "titel", (ev.risiko ? "⚠ " : "⚙ ") + (ev.desc || "")));
      zustand.karte = hinzu(k);
      if (zustand.beschaeftigt) tippenAn();
      break;
    }
    case "action_result": {
      zustand.aktion = "";
      lageZeigen();
      let k = zustand.karte;
      zustand.karte = null;
      if (!k) k = hinzu(el("div", "karte"));
      const zeichen = ev.ok === true ? "✓" : ev.ok === false ? "✗" : "•";
      const kurz = String(ev.text || "").trim();
      k.append(el("div", "ergebnis " + (ev.ok === true ? "ok" : ev.ok === false ? "fehler" : ""),
                  `${zeichen}  ${kurz.length > 600 ? kurz.slice(0, 600) + " …" : kurz}`));
      const bilder = el("div", "bilder");
      k.after(bilder);
      bilderZeigen(ev.text, bilder);
      break;
    }
    case "confirm": {
      tippenAus();
      const k = el("div", "karte frage");
      k.append(el("div", "titel", "❓ " + (ev.question || "Freigeben?")));
      if (ev.preview) k.append(el("pre", "", ev.preview));
      const wahl = el("div", "wahl");
      for (const [wert, text] of ev.options || []) {
        const b = el("button", "", text);
        b.onclick = async () => {
          wahl.querySelectorAll("button").forEach((x) => (x.disabled = true));
          b.textContent = "✓ " + text;
          if (wert === "no") handFrei();
          try { await anfrage("/entscheiden", { id: ev.id, wahl: wert }); }
          catch (e) { zeile("⚠ " + fehlerText(e), "warn"); }
          if (zustand.beschaeftigt) tippenAn();
        };
        wahl.append(b);
      }
      k.append(wahl);
      hinzu(k, true);
      break;
    }
    case "progress": {
      if (!zustand.fortschritt) {
        tippenAus();                                // Tipp-Punkte bleiben unter der Karte
        const k = el("div", "karte");
        k.append(el("div", "titel", ev.title || "arbeite …"), el("div", "dim"));
        const balken = el("div", "balken");
        balken.append(el("div"));
        k.append(balken);
        zustand.fortschritt = hinzu(k);
        if (zustand.beschaeftigt) tippenAn();
      }
      const k = zustand.fortschritt;
      k.children[1].textContent = ev.msg || "";
      if (typeof ev.pct === "number") k.querySelector(".balken div").style.width = ev.pct + "%";
      break;
    }
    case "progress_end":
      if (zustand.fortschritt) zustand.fortschritt.querySelector(".balken div").style.width = "100%";
      zustand.fortschritt = null;
      break;
    case "note": case "info": zeile(ev.text || ""); break;
    case "warn": zeile("⚠  " + (ev.text || ""), "warn"); break;
    case "error": zeile("✗  " + (ev.text || ""), "fehler"); break;
    default: break;                              // nutzer, receipt, puls, turn_end …
  }
}

async function senden() {
  const text = $("feld").value.trim();
  if (!text || zustand.beschaeftigt) return;
  const daten = { text };
  const anzeige = [];
  let fotoUrl = null;
  const anhang = { seite: zustand.seite, foto: zustand.foto };
  try {
    if (zustand.seite || zustand.foto) {
      const tab = await aktiverTab();
      daten.seite = { titel: tab.title || "", url: tab.url || "" };
      if (zustand.seite) {
        await seitenzugriff();
        const s = await seiteLesen(tab);
        daten.seite.text = s.text || "";
        daten.seite.auswahl = !!s.auswahl;
        anzeige.push(`📄 ${s.auswahl ? "Markierung auf " : ""}${tab.title || tab.url || "Seite"}`);
      }
    }
    if (zustand.foto) {
      daten.bild = zustand.foto.uri;
      fotoUrl = zustand.foto.uri;
      if (!zustand.seite) anzeige.push("📸 " + (zustand.foto.titel || "Bildschirmfoto"));
    }
  } catch (e) {
    zeile("⚠ " + (e.message || e), "warn");
    return;
  }

  $("feld").value = "";
  feldHoehe();
  zustand.seite = false;
  zustand.foto = null;
  anhaengeZeigen();
  const blase = nutzerBlase(text + (anzeige.length ? "\n" + anzeige.join(" ") : ""), fotoUrl);
  zustand.beschaeftigt = true;
  handTab = null;
  handRunde = crypto.randomUUID();
  knoepfe();
  tippenAn();
  kugelZeigen();
  let angekommen = false;

  try {
    const r = await anfrage("/chat", daten);
    angekommen = true;
    hinweis(null);
    const leser = r.body.getReader();
    const dekoder = new TextDecoder();
    let rest = "";
    for (;;) {
      const { value, done } = await leser.read();
      if (done) break;
      rest += dekoder.decode(value, { stream: true });
      let nl;
      while ((nl = rest.indexOf("\n")) >= 0) {
        const roh = rest.slice(0, nl).trim();
        rest = rest.slice(nl + 1);
        if (!roh) continue;
        try { ereignis(JSON.parse(roh)); } catch (_) { /* unvollständige Zeile */ }
      }
    }
  } catch (e) {
    if (!angekommen) {                       // nichts gesendet: Text und Anhänge zurück ins Feld
      blase.remove();
      if (!$("feld").value.trim()) { $("feld").value = text; feldHoehe(); }
      zustand.seite = zustand.seite || anhang.seite;
      zustand.foto = zustand.foto || anhang.foto;
      anhaengeZeigen();
    }
    if (Object.hasOwn(FEHLER_TEXTE, String(e.message))) hinweis(e.message);
    else zeile("✗  " + fehlerText(e), "fehler");
  } finally {
    zustand.beschaeftigt = false;
    zustand.aktion = "";
    zustand.ki = zustand.karte = zustand.fortschritt = null;
    handFrei("aufraeumen");
    tippenAus();
    if ($("chat").children.length === 1) $("leer").hidden = false;
    knoepfe();
    kugelZeigen();
    // Verlauf-Kennung nachziehen, ohne neu zu zeichnen (die Runde steht schon da)
    try {
      const z = await (await anfrage("/zustand")).json();
      zustand.verlaufKennung = JSON.stringify([z.chat, (z.verlauf || []).length]);
      zustandSetzen(z);
    } catch (_) {}
  }
}

function feldHoehe() {
  const f = $("feld");
  f.style.height = "auto";
  f.style.height = Math.min(f.scrollHeight, 180) + "px";
}

// --- Start -----------------------------------------------------------------
$("chat").addEventListener("click", (e) => {
  const knopf = e.target.closest("button[data-aktion]");
  if (knopf) blockAktion(knopf);
});
$("feld").addEventListener("input", () => { feldHoehe(); knoepfe(); });
$("feld").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); senden(); }
});
$("senden").onclick = () => (zustand.beschaeftigt ? stoppen() : senden());
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && zustand.beschaeftigt) { e.preventDefault(); stoppen(); } });

// Schnellknöpfe auf dem Startbild: schicken die Seite (oder die Markierung) mit einer kurzen Bitte.
const SCHNELL = {
  zusammenfassen: "Fass mir diese Seite kurz zusammen.",
  erklaeren: "Erklär mir das, was ich markiert habe – einfach und kurz.",
  antworten: "Schreib mir eine passende Antwort auf diese Nachricht.",
};
$("leer").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-schnell]");
  if (!b || zustand.beschaeftigt || !Object.hasOwn(SCHNELL, b.dataset.schnell)) return;
  zustand.seite = true;
  anhaengeZeigen();
  $("feld").value = SCHNELL[b.dataset.schnell];
  senden();
});
$("seite").onclick = () => { zustand.seite = !zustand.seite; anhaengeZeigen(); $("feld").focus(); };
$("foto").onclick = async () => {
  if (zustand.foto) { zustand.foto = null; anhaengeZeigen(); return; }
  $("foto").disabled = true;
  try { zustand.foto = await fotoMachen(); }
  catch (e) { zeile("⚠ Bildschirmfoto nicht möglich: " + (e.message || e), "warn"); }
  $("foto").disabled = false;
  anhaengeZeigen();
  $("feld").focus();
};
$("neu").onclick = async () => {
  if (zustand.beschaeftigt) return;
  try {
    const z = await (await anfrage("/neu")).json();
    zustand.verlaufKennung = "";
    zustandSetzen(z);
  } catch (e) { hinweis(e.message); }
};

// Was im Terminal oder im Desktop-Fenster passiert, zieht hier nach.
setInterval(() => { if (!zustand.beschaeftigt && !document.hidden) laden(); }, 8000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) laden(); });
chrome.storage.onChanged.addListener((neu) => { if (neu.port || neu.key) laden(); });   // nicht bei gemerkten Farben

// Solange die Seitenleiste offen ist, kommt das Seiten-Skript in den sichtbaren Tab: es merkt sich das zuletzt
// benutzte Textfeld für „Einsetzen“. Ohne offene Seitenleiste und ohne Rechtsklick läuft es auf keiner Seite.
async function seitenSkript(tabId) {
  try {
    const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: () => !!window.__nemiGeladen });
    if (!r || !r.result) await chrome.scripting.executeScript({ target: { tabId }, files: ["seitentext.js", "content.js"] });
  } catch (_) {}                                   // chrome://, Web Store …: dort geht es nicht
}
chrome.tabs.onActivated.addListener(({ tabId }) => seitenSkript(tabId));
chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status === "complete" && tab.active) seitenSkript(tabId);
});
aktiverTab().then((tab) => seitenSkript(tab.id)).catch(() => {});

chrome.storage.local.get({ farben: null, hell: false }).then((s) => farbenSetzen(s.farben, s.hell));
laden();
knoepfe();
$("feld").focus();
