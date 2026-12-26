// Markdown lab: a small, safe Markdown renderer shared by the Playground demo and the text tools.
// Raw HTML is always shown as text, and only http, https, mailto, anchor and relative links become links.
(() => {
  const escapeHtml = (text) => String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");

  const safeUrl = (url) => {
    const clean = String(url || "").trim();
    const low = clean.toLowerCase();
    return /^(https?:\/\/|mailto:|#|\/|\.\.?\/)/.test(low) ? clean : "";
  };

  const inline = (text) => {
    const codes = [];
    const links = [];
    let out = String(text).replace(/`([^`\n]+)`/g, (_, code) => {
      codes.push(code);
      return `\x00${codes.length - 1}\x00`;
    });
    out = out.replace(/\[([^\]\n]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g, (_, label, url) => {
      links.push([label, safeUrl(url)]);
      return `\x01${links.length - 1}\x01`;
    });
    out = escapeHtml(out);
    out = out.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
    out = out.replace(/(^|[^\w*])\*([^*\n]+)\*(?![\w*])/g, "$1<em>$2</em>");
    out = out.replace(/(^|[^\w_])_([^_\n]+)_(?![\w_])/g, "$1<em>$2</em>");
    out = out.replace(/~~([^~\n]+)~~/g, "<del>$1</del>");
    out = out.replace(/\\\n/g, "<br>\n").replace(/ {2}\n/g, "<br>\n");
    links.forEach(([label, href], index) => {
      const inside = escapeHtml(label).replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[^\w*])\*([^*\n]+)\*(?![\w*])/g, "$1<em>$2</em>");
      const token = `\x01${index}\x01`;
      out = out.split(token).join(href ? `<a href="${escapeHtml(href)}" rel="noopener noreferrer" target="_blank">${inside}</a>` : inside);
    });
    codes.forEach((code, index) => {
      out = out.split(`\x00${index}\x00`).join(`<code>${escapeHtml(code)}</code>`);
    });
    return out;
  };

  const splitRow = (line) => {
    let text = line.trim();
    if (text.startsWith("|")) text = text.slice(1);
    if (text.endsWith("|") && !text.endsWith("\\|")) text = text.slice(0, -1);
    const cells = [];
    let buf = "";
    let escaped = false;
    for (const ch of text) {
      if (escaped) { buf += ch; escaped = false; }
      else if (ch === "\\") escaped = true;
      else if (ch === "|") { cells.push(buf); buf = ""; }
      else buf += ch;
    }
    cells.push(buf);
    return cells;
  };

  const HEADING = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
  const FENCE = /^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*$/;
  const RULE = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/;
  const QUOTE = /^\s{0,3}>\s?(.*)$/;
  const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
  const TABLE_GAP = /^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$/;
  const TASK = /^\[([ xX])\]\s+(.*)$/;

  const startsBlock = (lines, at) => {
    const line = lines[at];
    if (FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line) || ITEM.test(line)) return true;
    return line.includes("|") && at + 1 < lines.length && TABLE_GAP.test(lines[at + 1]) && lines[at + 1].includes("|");
  };

  const alignOf = (aligns, index) => (aligns[index] ? ` style="text-align: ${aligns[index]}"` : "");

  const render = (source) => {
    const lines = String(source || "").replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    let at = 0;
    while (at < lines.length) {
      const line = lines[at];
      if (!line.trim()) { at += 1; continue; }
      const fence = line.match(FENCE);
      if (fence) {
        const marker = fence[1];
        const language = fence[2];
        at += 1;
        const body = [];
        const close = new RegExp("^\\s{0,3}" + (marker[0] === "`" ? "`" : "~") + "{" + marker.length + ",}\\s*$");
        while (at < lines.length && !close.test(lines[at])) { body.push(lines[at]); at += 1; }
        if (at < lines.length) at += 1;
        const cls = language ? ` class="lang-${escapeHtml(language)}"` : "";
        out.push(`<pre><code${cls}>${escapeHtml(body.join("\n"))}</code></pre>`);
        continue;
      }
      const heading = line.match(HEADING);
      if (heading) {
        const level = heading[1].length;
        out.push(`<h${level}>${inline(heading[2])}</h${level}>`);
        at += 1;
        continue;
      }
      if (RULE.test(line)) { out.push("<hr>"); at += 1; continue; }
      if (line.includes("|") && at + 1 < lines.length && TABLE_GAP.test(lines[at + 1]) && lines[at + 1].includes("|")) {
        const header = splitRow(line).map((cell) => cell.trim());
        const aligns = splitRow(lines[at + 1]).map((cell) => {
          const mark = cell.trim();
          if (mark.startsWith(":") && mark.endsWith(":")) return "center";
          if (mark.endsWith(":")) return "right";
          if (mark.startsWith(":")) return "left";
          return "";
        });
        at += 2;
        const rows = [];
        while (at < lines.length && lines[at].trim() && lines[at].includes("|")) {
          rows.push(splitRow(lines[at]).map((cell) => cell.trim()));
          at += 1;
        }
        const table = ["<table><thead><tr>"];
        header.forEach((cell, index) => table.push(`<th${alignOf(aligns, index)}>${inline(cell)}</th>`));
        table.push("</tr></thead><tbody>");
        rows.forEach((row) => {
          table.push("<tr>");
          header.forEach((_, index) => table.push(`<td${alignOf(aligns, index)}>${inline(row[index] || "")}</td>`));
          table.push("</tr>");
        });
        table.push("</tbody></table>");
        out.push(table.join(""));
        continue;
      }
      if (QUOTE.test(line)) {
        const quoted = [];
        while (at < lines.length && QUOTE.test(lines[at])) { quoted.push(lines[at].replace(QUOTE, "$1")); at += 1; }
        out.push(`<blockquote>${render(quoted.join("\n"))}</blockquote>`);
        continue;
      }
      const item = line.match(ITEM);
      if (item) {
        const base = item[1].length;
        const ordered = /\d/.test(item[2][0]);
        const items = [];
        while (at < lines.length) {
          const one = lines[at].match(ITEM);
          if (!one || one[1].length > base + 1 || /\d/.test(one[2][0]) !== ordered) break;
          items.push(one[3]);
          at += 1;
        }
        const rounded = [];
        items.forEach((one) => {
          const done = one.match(TASK);
          if (done) {
            const checked = done[1].toLowerCase() === "x" ? " checked" : "";
            rounded.push(`<li><input type="checkbox" disabled${checked}> ${inline(done[2])}</li>`);
          } else rounded.push(`<li>${inline(one)}</li>`);
        });
        const tag = ordered ? "ol" : "ul";
        out.push(`<${tag}>${rounded.join("")}</${tag}>`);
        continue;
      }
      const para = [line];
      at += 1;
      while (at < lines.length && lines[at].trim() && !startsBlock(lines, at)) { para.push(lines[at]); at += 1; }
      out.push(`<p>${inline(para.join("\n"))}</p>`);
    }
    return out.join("\n");
  };

  window.NebulaMarkdown = { render, inline, escapeHtml };
})();
