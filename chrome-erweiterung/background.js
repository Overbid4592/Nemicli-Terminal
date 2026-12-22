// NemiCLI – Rechtsklick-Menü und Seitenleiste in Chrome.
// Redet NUR mit dem laufenden NemiCLI auf http://127.0.0.1:<port> (Standard 9000),
// mit dem Geheimschlüssel aus den Einstellungen (X-Nemi-Key).

const STANDARD_PORT = 9000;

// Klick aufs Symbol öffnet die Seitenleiste (Chat).
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "nemi-antwort",
    title: "🐈 Nemi antwortet (ins Textfeld)",
    contexts: ["page", "editable", "selection"],
  });
  chrome.contextMenus.create({
    id: "nemi-antwort-senden",
    title: "🐈 Nemi antwortet und sendet",
    contexts: ["page", "editable", "selection"],
  });
  chrome.contextMenus.create({
    id: "nemi-erklaer",
    title: "🐈 Nemi, erklär mir das",
    contexts: ["selection"],
  });
});

async function einstellungen() {
  const s = await chrome.storage.local.get({ port: STANDARD_PORT, key: "" });
  return { port: Number(s.port) || STANDARD_PORT, key: String(s.key || "") };
}

// Antwortet auf dem Port wirklich NemiCLI? Erst dann gehen Schlüssel und Seiteninhalt hinaus – sonst
// bekäme sie jedes Programm, das gerade auf dem Port lauscht. NemiCLI unterschreibt eine Zufallszahl
// mit dem Schlüssel (HMAC-SHA256); das Ergebnis gilt eine Minute.
let geprueft = { port: 0, bis: 0 };

async function echtesNemi(port, key) {
  if (geprueft.port === port && Date.now() < geprueft.bis) return;
  const zufall = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  let antwort;
  try {
    antwort = await (await fetch(`http://127.0.0.1:${port}/hallo?nonce=${zufall}`)).json();
  } catch (e) {
    throw new Error("NemiCLI läuft nicht (oder anderer Port). NemiCLI starten und nochmal versuchen.");
  }
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(`nemicli:${zufall}`)));
  const soll = Array.from(sig, (b) => b.toString(16).padStart(2, "0")).join("");
  if (!antwort || antwort.beweis !== soll) {
    throw new Error(`Auf Port ${port} antwortet nicht NemiCLI (oder der Schlüssel stimmt nicht) – nichts gesendet.`);
  }
  geprueft = { port, bis: Date.now() + 60000 };
}

async function anNemi(pfad, daten) {
  const { port, key } = await einstellungen();
  if (!key) throw new Error("Kein Geheimschlüssel eingetragen – in NemiCLI /chrome tippen und den Schlüssel in den Erweiterungs-Einstellungen eintragen.");
  await echtesNemi(port, key);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 240000);
  // Chrome beendet dieses Skript nach 30 Sekunden Ruhe; ein Chrome-Aufruf zwischendurch hält es wach. NemiCLI schickt
  // bei langen Antworten vorab Leerzeichen, damit auch die Anfrage selbst nicht als hängend gilt.
  const wach = setInterval(() => chrome.runtime.getPlatformInfo().catch(() => {}), 20000);
  let r, j;
  try {
    r = await fetch(`http://127.0.0.1:${port}${pfad}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Nemi-Key": key },
      body: JSON.stringify(daten),
      signal: ctrl.signal,
    });
    j = await r.json().catch((e) => { if (r.ok) throw e; return {}; });
  } catch (e) {
    throw new Error(ctrl.signal.aborted ? "Die Antwort hat zu lange gedauert."
      : r ? "Die Verbindung zu NemiCLI ist abgebrochen."
      : "NemiCLI läuft nicht (oder anderer Port). NemiCLI starten und nochmal versuchen.");
  } finally {
    clearTimeout(timer);
    clearInterval(wach);
  }
  if (!r.ok || j.fehler) throw new Error(j.fehler || `Fehler ${r.status}`);
  return j.antwort || "";
}

// Nachricht an das Seiten-Skript. Fehlt es (es wird erst bei Bedarf eingespielt),
// wird es eingespritzt und nochmal versucht.
async function sende(tabId, msg) {
  try {
    return await chrome.tabs.sendMessage(tabId, msg);
  } catch (e) {
    try {
      await chrome.scripting.executeScript({ target: { tabId }, files: ["seitentext.js", "content.js"] });
    } catch (e2) {
      throw new Error("Auf dieser Seite geht das nicht (" + (e2.message || e2) + ")");
    }
    return await chrome.tabs.sendMessage(tabId, msg);
  }
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!tab || !tab.id) return;
  const tabId = tab.id;
  try {
    if (info.menuItemId === "nemi-antwort" || info.menuItemId === "nemi-antwort-senden") {
      const senden = info.menuItemId === "nemi-antwort-senden";
      await sende(tabId, { typ: "status", text: "🐈 Nemi liest und schreibt …" });
      const seite = await sende(tabId, { typ: "sammeln", auswahl: info.selectionText || "" });
      const antwort = await anNemi("/antwort", {
        text: seite.text, titel: tab.title || "", url: tab.url || "",
      });
      await sende(tabId, { typ: "einfuegen", text: antwort, senden });
    } else if (info.menuItemId === "nemi-erklaer") {
      await sende(tabId, { typ: "status", text: "🐈 Nemi überlegt …" });
      const antwort = await anNemi("/erklaer", {
        text: info.selectionText || "", titel: tab.title || "", url: tab.url || "",
      });
      await sende(tabId, { typ: "zeigen", text: antwort });
    }
  } catch (e) {
    const text = "⚠ " + (e && e.message ? e.message : String(e));
    try { await sende(tabId, { typ: "zeigen", text }); }
    catch (_) {
      // Seite lässt kein Skript zu (chrome://, Web Store …): Hinweis über Chrome
      try {
        chrome.notifications.create({ type: "basic", iconUrl: "icon.png", title: "NemiCLI", message: text });
      } catch (_2) {}
    }
  }
});
