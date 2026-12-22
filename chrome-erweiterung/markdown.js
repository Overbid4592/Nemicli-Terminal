// Kleiner Markdown-Leser für die Seitenleiste. Alles wird erst maskiert, dann gezielt
// formatiert – so landet nie fremdes HTML im Fenster. Klickbar sind nur https-Links.

const NemiMarkdown = (() => {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function inline(s) {
    return s.split(/(`[^`\n]+`)/).map((teil, i) => {
      if (i % 2 === 1) return "<code>" + esc(teil.slice(1, -1)) + "</code>";
      return esc(teil)
        .replace(/\[([^\]]+)\]\((https:\/\/[^\s)"]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, "$1<em>$2</em>")
        .replace(/~~([^~]+)~~/g, "<del>$1</del>");
    }).join("");
  }

  function tabelle(zeilen) {
    const zellen = (z) => z.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    const kopf = zellen(zeilen[0]);
    const rumpf = zeilen.slice(/^\s*\|?[\s:-]+\|/.test(zeilen[1] || "") ? 2 : 1);
    return "<table><tr>" + kopf.map((c) => "<th>" + inline(c) + "</th>").join("") + "</tr>"
      + rumpf.map((z) => "<tr>" + zellen(z).map((c) => "<td>" + inline(c) + "</td>").join("") + "</tr>").join("")
      + "</table>";
  }

  function bloecke(text) {
    const zeilen = text.split("\n");
    let html = "", absatz = [], liste = null;
    const absatzZu = () => { if (absatz.length) { html += "<p>" + absatz.map(inline).join("<br>") + "</p>"; absatz = []; } };
    const listeZu = () => { if (liste) { html += `<${liste.art}${liste.start > 1 ? ` start="${liste.start}"` : ""}>` + liste.punkte.map((p) => "<li>" + inline(p) + "</li>").join("") + `</${liste.art}>`; liste = null; } };
    for (let i = 0; i < zeilen.length; i++) {
      const z = zeilen[i];
      let m;
      if (!z.trim()) {
        absatzZu();
        // Leerzeile zwischen zwei Punkten derselben Liste: die Liste geht weiter (sonst zählt sie wieder ab 1)
        const naechste = zeilen.slice(i + 1).find((x) => x.trim()) || "";
        const punkt = naechste.match(/^\s*(?:([-*+])|\d+[.)])\s+\S/);
        if (!punkt || !liste || liste.art !== (punkt[1] ? "ul" : "ol")) listeZu();
        continue;
      }
      if ((m = z.match(/^\s*#{1,6}\s+(.*)$/))) { absatzZu(); listeZu(); html += "<h4>" + inline(m[1]) + "</h4>"; continue; }
      if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(z)) { absatzZu(); listeZu(); html += "<hr>"; continue; }
      if (z.trim().startsWith("|")) {
        absatzZu(); listeZu();
        const block = [];
        while (i < zeilen.length && zeilen[i].trim().startsWith("|")) block.push(zeilen[i++]);
        i--;
        html += tabelle(block);
        continue;
      }
      if ((m = z.match(/^\s*>\s?(.*)$/))) { absatzZu(); listeZu(); html += "<blockquote>" + inline(m[1]) + "</blockquote>"; continue; }
      if ((m = z.match(/^\s*(?:([-*+])|(\d+)[.)])\s+(.*)$/))) {
        absatzZu();
        const art = m[1] ? "ul" : "ol";
        if (!liste || liste.art !== art) { listeZu(); liste = { art, punkte: [], start: Number(m[2]) || 1 }; }
        liste.punkte.push(m[3]);
        continue;
      }
      if (liste && /^\s{2,}\S/.test(z)) { liste.punkte[liste.punkte.length - 1] += " " + z.trim(); continue; }
      listeZu();
      absatz.push(z);
    }
    absatzZu(); listeZu();
    return html;
  }

  // Text und Code-Blöcke trennen. Ein Block darf eingerückt sein (in Listen); seine Einrückung fällt dann weg.
  // Beim Schreiben ist der letzte Block oft noch offen: Er zählt bis zum Ende als Code.
  function teilen(text) {
    const teile = [];
    let normal = [], block = null;
    for (const z of text.split("\n")) {
      if (block) {
        const zu = z.match(/^\s*(`{3,})\s*$/);
        if (zu && zu[1].length >= block.zaun) { teile.push({ sprache: block.sprache, code: block.code.join("\n") }); block = null; }
        else block.code.push(z.slice(Math.min(block.einzug, z.search(/\S|$/))));
        continue;
      }
      const auf = z.match(/^(\s*)(`{3,})([^`]*)$/);
      if (auf) {
        teile.push({ zeilen: normal });
        normal = [];
        block = { einzug: auf[1].length, zaun: auf[2].length, sprache: auf[3].trim().toLowerCase(), code: [] };
      } else normal.push(z);
    }
    teile.push(block ? { sprache: block.sprache, code: block.code.join("\n") } : { zeilen: normal });
    return teile;
  }

  function render(text) {
    return teilen(String(text || "")).map(({ sprache, code, zeilen }) => {
      if (zeilen) return bloecke(zeilen.join("\n"));
      if (sprache === "entwurf") {             // fertiger Text zum Übernehmen
        return '<div class="entwurf"><div class="entwurf-kopf">✍ Entwurf</div>'
          + '<div class="entwurf-text">' + esc(code) + "</div>"
          + '<div class="entwurf-knoepfe"><button data-aktion="einfuegen">✍ Ins Textfeld</button>'
          + '<button data-aktion="kopieren">⧉ Kopieren</button></div></div>';
      }
      return '<div class="code"><button data-aktion="kopieren" title="Kopieren">⧉</button>'
        + "<pre><code>" + esc(code) + "</code></pre></div>";
    }).join("");
  }

  return { render };
})();
