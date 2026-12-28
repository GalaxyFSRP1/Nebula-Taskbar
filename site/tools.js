// Text tools: counts, clean-ups, find and replace, word frequencies, links, encoders, JSON and SHA hashes. Everything stays in this tab.
(() => {
  const box = document.getElementById("tool-text");
  if (!box) return;
  const one = (id) => document.getElementById(id);
  const said = one("tool-said");
  const undoButton = one("tool-undo");
  let past = [];
  const SAMPLE = "The quick brown fox jumps over the lazy dog. It was a bright cold day in April, and the clocks were striking thirteen.\n\nSmall tools should be quick, private and easy to understand.";

  const say = (text) => { if (said) said.textContent = text; };
  const seconds = (value) => {
    if (!value) return "0 sec";
    if (value < 60) return `${Math.max(1, Math.round(value))} sec`;
    const minutes = Math.floor(value / 60), rest = Math.round(value % 60);
    return `${minutes} min ${String(rest).padStart(2, "0")} sec`;
  };
  const stats = () => {
    const text = box.value;
    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    const sentences = text.trim() ? text.split(/[.!?]+(?:\s+|$)/).map((part) => part.trim()).filter(Boolean).length || 1 : 0;
    const lines = text ? text.split(/\r\n|\r|\n/).length : 0;
    const set = (id, value) => { const el = one(id); if (el) el.textContent = value; };
    set("st-words", words.toLocaleString());
    set("st-chars", text.length.toLocaleString());
    set("st-nospace", text.replace(/\s/g, "").length.toLocaleString());
    set("st-sentences", sentences.toLocaleString());
    set("st-lines", lines.toLocaleString());
    set("st-read", seconds(words * 0.3));
    set("st-speak", seconds(words * 60 / 130));
    if (undoButton) undoButton.disabled = !past.length;
  };
  const remember = () => {
    past.push(box.value);
    if (past.length > 40) past.shift();
  };
  const set = (text, message) => {
    box.value = text;
    stats();
    if (message) say(message);
    box.focus();
  };
  const apply = (message, work) => {
    const before = box.value;
    let after;
    try {
      after = work(before);
    } catch (error) {
      say(`Could not do that: ${error && error.message ? error.message : "the text is not the right shape"}.`);
      return;
    }
    if (after === before) {
      say("Nothing changed.");
      return;
    }
    remember();
    set(after, message);
  };

  const words = (text) => text.split(/[^A-Za-z0-9]+/).filter(Boolean);
  const lines = (text) => text.split(/\r\n|\r|\n/);
  const base64Encode = (text) => {
    const bytes = new TextEncoder().encode(text);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(binary);
  };
  const base64Decode = (text) => {
    const clean = text.replace(/\s/g, "").replace(/-/g, "+").replace(/_/g, "/");
    const padded = clean + "=".repeat((4 - (clean.length % 4)) % 4);
    const binary = atob(padded);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  };

  const decodeHtml = (text) => {
    const area = document.createElement("textarea");
    area.innerHTML = text;
    return area.value;
  };
  const wrapLine = (line, width) => {
    if (line.length <= width) return line;
    const out = [];
    let rest = line.trim();
    while (rest.length > width) {
      let cut = rest.lastIndexOf(" ", width);
      if (cut <= 0) cut = width;
      out.push(rest.slice(0, cut).trimEnd());
      rest = rest.slice(cut).trimStart();
    }
    if (rest) out.push(rest);
    return out.join("\n");
  };

  const jobs = {
    upper: ["Changed to capitals.", (text) => text.toUpperCase()],
    lower: ["Changed to small letters.", (text) => text.toLowerCase()],
    sentence: ["Changed to sentences.", (text) => text.toLowerCase().replace(/(^\s*|[.!?]\s+|\n\s*)([a-z])/g, (m, lead, letter) => lead + letter.toUpperCase())],
    title: ["Capitalized every word.", (text) => text.toLowerCase().replace(/\b([a-z])/g, (m) => m.toUpperCase())],
    camel: ["Changed to camelCase.", (text) => {
      const parts = words(text).map((part) => part.toLowerCase());
      return parts.map((part, i) => i ? part.charAt(0).toUpperCase() + part.slice(1) : part).join("");
    }],
    snake: ["Joined with underscores.", (text) => words(text).map((part) => part.toLowerCase()).join("_")],
    kebab: ["Joined with hyphens.", (text) => words(text).map((part) => part.toLowerCase()).join("-")],
    slug: ["Made a link slug.", (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "")],
    "sort-asc": ["Sorted lines from A to Z.", (text) => lines(text).sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" })).join("\n")],
    "sort-desc": ["Sorted lines from Z to A.", (text) => lines(text).sort((a, b) => b.localeCompare(a, undefined, { sensitivity: "base" })).join("\n")],
    unique: ["Removed double lines.", (text) => [...new Set(lines(text))].join("\n")],
    "no-empty": ["Removed empty lines.", (text) => lines(text).filter((line) => line.trim()).join("\n")],
    "reverse-lines": ["Turned the lines around.", (text) => lines(text).reverse().join("\n")],
    "number-lines": ["Numbered the lines.", (text) => lines(text).map((line, i) => `${i + 1}. ${line}`).join("\n")],
    "shuffle-lines": ["Shuffled the lines.", (text) => {
      const parts = lines(text);
      for (let i = parts.length - 1; i > 0; i -= 1) {
        const j = Math.floor(Math.random() * (i + 1));
        [parts[i], parts[j]] = [parts[j], parts[i]];
      }
      return parts.join("\n");
    }],
    "sort-length": ["Sorted the lines from shortest to longest.", (text) => lines(text).map((line, i) => ({ line, i })).sort((a, b) => a.line.length - b.line.length || a.line.localeCompare(b.line, undefined, { sensitivity: "base" }) || a.i - b.i).map((one) => one.line).join("\n")],
    "expand-tabs": ["Expanded tabs into four spaces.", (text) => text.replace(/\t/g, "    ")],
    trim: ["Trimmed the edges.", (text) => lines(text).map((line) => line.trim()).join("\n").replace(/^\n+|\n+$/g, "")],
    squash: ["Squashed extra spaces.", (text) => text.replace(/[ \t]+/g, " ").replace(/ *\n */g, "\n").replace(/\n{3,}/g, "\n\n").trim()],
    "join-lines": ["Joined the lines into one.", (text) => lines(text).map((line) => line.trim()).filter(Boolean).join(" ")],
    "reverse-text": ["Read the text backwards.", (text) => Array.from(text).reverse().join("")],
    "sort-words": ["Sorted every word from A to Z.", (text) => words(text).sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" })).join(" ")],
    "word-count": ["Counted every word, most used first.", (text) => {
      const counts = new Map();
      words(text.toLowerCase()).forEach((word) => counts.set(word, (counts.get(word) || 0) + 1));
      if (!counts.size) throw new Error("there are no words to count");
      return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([word, count]) => `${word}  ${count}`).join("\n");
    }],
    "extract-links": ["Kept only the links.", (text) => {
      const found = [...new Set((text.match(/https?:\/\/[^\s<>"'`]+/gi) || []).map((link) => link.replace(/[.,;:)\]}]+$/, "")))];
      if (!found.length) throw new Error("there are no http or https links in the text");
      return found.join("\n");
    }],
    "extract-emails": ["Kept only the email addresses.", (text) => {
      const found = [...new Set(text.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi) || [])];
      if (!found.length) throw new Error("there are no email addresses in the text");
      return found.join("\n");
    }],
    "letter-frequency": ["Counted every letter, most used first.", (text) => {
      const counts = new Map();
      (text.toLowerCase().match(/\p{L}/gu) || []).forEach((letter) => counts.set(letter, (counts.get(letter) || 0) + 1));
      if (!counts.size) throw new Error("there are no letters to count");
      return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([letter, count]) => `${letter}  ${count}`).join("\n");
    }],
    "extract-numbers": ["Kept only the numbers.", (text) => {
      const found = text.match(/-?\d+(?:[.,]\d+)?/g) || [];
      if (!found.length) throw new Error("there are no numbers in the text");
      return found.join("\n");
    }],
    "sort-numbers": ["Sorted the numbers from smallest to largest.", (text) => {
      const found = (text.match(/-?\d+(?:[.,]\d+)?/g) || []).map((raw) => ({ raw, value: Number(raw.replace(",", ".")) }));
      if (!found.length) throw new Error("there are no numbers to sort");
      return found.sort((a, b) => a.value - b.value).map((one) => one.raw).join("\n");
    }],
    "extract-ips": ["Kept only the IPv4 addresses.", (text) => {
      const ok = (address) => address.split(".").every((part) => Number(part) <= 255);
      const found = [...new Set((text.match(/\b(?:\d{1,3}\.){3}\d{1,3}\b/g) || []).filter(ok))];
      if (!found.length) throw new Error("there are no IPv4 addresses in the text");
      return found.join("\n");
    }],
    "extract-cidrs": ["Kept only the CIDR ranges.", (text) => {
      const ok = (cidr) => cidr.split("/")[0].split(".").every((part) => Number(part) <= 255);
      const found = [...new Set((text.match(/\b(?:\d{1,3}\.){3}\d{1,3}\/(?:[0-9]|[12][0-9]|3[0-2])\b/g) || []).filter(ok))];
      if (!found.length) throw new Error("there are no CIDR ranges like 192.168.1.0/24 in the text");
      return found.join("\n");
    }],
    "extract-hex": ["Kept only the hex colours.", (text) => {
      const found = [...new Set((text.match(/#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b/g) || []).map((colour) => colour.toLowerCase()))];
      if (!found.length) throw new Error("there are no hex colours like #2eb4ff in the text");
      return found.join("\n");
    }],
    "extract-dates": ["Kept only the dates, in YYYY-MM-DD form.", (text) => {
      const normalize = (raw) => {
        const parts = raw.split(/[\/.-]/);
        let a = parts[0], b = parts[1], c = parts[2];
        if (a.length === 4) return `${a}-${b.padStart(2, "0")}-${c.padStart(2, "0")}`;
        if (c.length === 2) c = (Number(c) >= 70 ? "19" : "20") + c;
        const aNum = Number(a), bNum = Number(b);
        if (aNum > 12 && bNum <= 12) return `${c}-${b.padStart(2, "0")}-${a.padStart(2, "0")}`;
        if (bNum > 12 && aNum <= 12) return `${c}-${a.padStart(2, "0")}-${b.padStart(2, "0")}`;
        return `${c}-${b.padStart(2, "0")}-${a.padStart(2, "0")}`;
      };
      const found = [...new Set((text.match(/\b(?:\d{4}[\/.-]\d{1,2}[\/.-]\d{1,2}|\d{1,2}[\/.-]\d{1,2}[\/.-]\d{2,4})\b/g) || []).map(normalize))];
      if (!found.length) throw new Error("there are no dates like 2025-04-21 or 21/04/2025 in the text");
      return found.join("\n");
    }],
    "strip-punctuation": ["Removed punctuation.", (text) => text.replace(/\p{P}/gu, "")],
    rot13: ["Turned every letter 13 places around.", (text) => text.replace(/[A-Za-z]/g, (letter) => {
      const base = letter <= "Z" ? 65 : 97;
      return String.fromCharCode(((letter.charCodeAt(0) - base + 13) % 26) + base);
    })],
    "base64-encode": ["Encoded as Base64.", base64Encode],
    "base64-decode": ["Decoded from Base64.", base64Decode],
    "url-encode": ["Made safe for a link.", (text) => encodeURIComponent(text)],
    "url-decode": ["Decoded from a link.", (text) => decodeURIComponent(text)],
    "json-pretty": ["Tidied the JSON.", (text) => JSON.stringify(JSON.parse(text), null, 2)],
    "json-min": ["Made the JSON small.", (text) => JSON.stringify(JSON.parse(text))],
    "markdown-html": ["Turned the Markdown into HTML.", (text) => {
      if (!window.NebulaMarkdown) throw new Error("the Markdown helper did not load");
      const out = window.NebulaMarkdown.render(text).trim();
      if (!out) throw new Error("there is no Markdown to turn into HTML");
      return out;
    }],
    "strip-html": ["Stripped the HTML tags and decoded the text.", (text) => {
      const withoutBlocks = text.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, " ");
      const stripped = withoutBlocks.replace(/<[^>]*>/g, " ").replace(/[ \t]+/g, " ").replace(/ *\n */g, "\n").replace(/\n{3,}/g, "\n\n").trim();
      const decoded = decodeHtml(stripped);
      if (!decoded) throw new Error("there is no text left after removing the tags");
      return decoded;
    }],
    "escape-html": ["Escaped the HTML characters.", (text) => text.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]))],
    "unescape-html": ["Decoded the HTML entities.", (text) => decodeHtml(text)],
    "extract-hashtags": ["Kept only the hashtags.", (text) => {
      const seen = new Map();
      for (const tag of text.match(/(?<![\w&])#[\p{L}\p{N}_]+/gu) || []) {
        const key = tag.toLowerCase();
        if (!seen.has(key)) seen.set(key, tag);
      }
      if (!seen.size) throw new Error("there are no hashtags like #nebula in the text");
      return [...seen.values()].join("\n");
    }],
    "extract-mentions": ["Kept only the @mentions.", (text) => {
      const seen = new Map();
      for (const raw of text.match(/(?<![\w@])@[A-Za-z0-9_.-]{2,}/g) || []) {
        const handle = raw.replace(/[.]+$/, "");
        const key = handle.toLowerCase();
        if (handle.length > 1 && !seen.has(key)) seen.set(key, handle);
      }
      if (!seen.size) throw new Error("there are no @mentions in the text");
      return [...seen.values()].join("\n");
    }],
    "extract-md-links": ["Kept the Markdown links as label and address.", (text) => {
      const seen = new Map();
      const pattern = /!?\[([^\]]*)\]\(\s*<?([^\s)>]+)>?(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)/g;
      let match;
      while ((match = pattern.exec(text))) {
        const label = match[1].trim() || match[2];
        if (!seen.has(match[2])) seen.set(match[2], `${label} — ${match[2]}`);
      }
      if (!seen.size) throw new Error("there are no Markdown links like [text](https://example.com) in the text");
      return [...seen.values()].join("\n");
    }],
    "dedupe-words": ["Removed repeated words, keeping the first one.", (text) => {
      const seen = new Set();
      let changed = false;
      const kept = text.split(/(\s+)/).filter((token) => {
        if (!token || /^\s+$/.test(token)) return true;
        const key = token.toLowerCase().replace(/[^\p{L}\p{N}']/gu, "");
        if (!key) return true;
        if (seen.has(key)) { changed = true; return false; }
        seen.add(key);
        return true;
      });
      if (!changed) return text;
      return kept.join("").replace(/[ \t]{2,}/g, " ").replace(/ *\n */g, "\n").replace(/[ \t]+$/gm, "").trim();
    }],
    "wrap-80": ["Wrapped the long lines at 80 characters.", (text) => lines(text).map((line) => wrapLine(line, 80)).join("\n")],
    "unwrap-lines": ["Unwrapped the lines back into paragraphs.", (text) => {
      function joinOne(block) {
        return block.split(/\r\n|\r|\n/).map((line) => line.trim()).filter(Boolean).join(" ").replace(/[ \t]+/g, " ");
      }
      if (!text.trim()) throw new Error("there is no text to unwrap");
      return text.split(/\r\n|\r|\n\s*\r?\n/).map(joinOne).filter(Boolean).join("\n\n");
    }],
    "reverse-words": ["Turned every line's words around.", (text) => lines(text).map((line) => line.trim() ? line.trim().split(/\s+/).reverse().join(" ") : line).join("\n")],
    "strip-accents": ["Removed the accents and diacritics.", (text) => {
      const extra = { "ß": "ss", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th" };
      return text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[ßæÆœŒøØłŁđĐðÐþÞ]/g, (ch) => extra[ch]);
    }],
    pascal: ["Changed to PascalCase.", (text) => {
      const parts = words(text).map((part) => part.toLowerCase());
      if (!parts.length) throw new Error("there are no words to change");
      return parts.map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join("");
    }],
    "sort-unique": ["Sorted the lines and removed duplicates.", (text) => {
      const seen = new Set(), kept = [];
      for (const line of lines(text)) {
        if (!line.trim() || seen.has(line)) continue;
        seen.add(line);
        kept.push(line);
      }
      if (!kept.length) throw new Error("there are no lines to sort");
      return kept.sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" })).join("\n");
    }],
    "remove-line-numbers": ["Removed the line numbers.", (text) => {
      let changed = false;
      const out = lines(text).map((line) => {
        const next = line.replace(/^\s*(?:\[\d+\]|\(\d+\)|\d+[.)])\s+/, "");
        if (next !== line) changed = true;
        return next;
      });
      if (!changed) throw new Error("there are no numbered lines like 1. or 2) in the text");
      return out.join("\n");
    }],
    "extract-urls": ["Kept only the URLs.", (text) => {
      const seen = new Map();
      for (const raw of text.match(/\b(?:https?:\/\/|ftp:\/\/|www\.)[^\s<>"'`]+/gi) || []) {
        const url = raw.replace(/[.,;:!?)\]}]+$/, "");
        const key = url.toLowerCase();
        if (url && !seen.has(key)) seen.set(key, url);
      }
      if (!seen.size) throw new Error("there are no URLs like https://example.com or www.example.com in the text");
      return [...seen.values()].join("\n");
    }],
    "extract-md-headings": ["Kept only the Markdown headings.", (text) => {
      const found = lines(text).map((line) => line.trim()).filter((line) => /^#{1,6}\s+\S/.test(line));
      if (!found.length) throw new Error("there are no Markdown headings like ## Title in the text");
      return found.join("\n");
    }],
    "strip-markdown": ["Stripped the Markdown to plain text.", (text) => {
      let out = text
        .replace(/```[^\n]*\n?/g, "")
        .replace(/~~~[^\n]*\n?/g, "")
        .replace(/`([^`\n]+)`/g, "$1")
        .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1 ($2)")
        .replace(/^\s{0,3}#{1,6}\s+/gm, "")
        .replace(/^\s{0,3}>\s?/gm, "")
        .replace(/^\s*[-*+]\s+\[[ xX]\]\s+/gm, "")
        .replace(/^\s*[-*+]\s+/gm, "")
        .replace(/^\s*\d+[.)]\s+/gm, "")
        .replace(/^\s*([-*_]\s*){3,}$/gm, "")
        .replace(/<\/?[A-Za-z][^>]*>/g, "");
      out = out
        .replace(/(\*\*|__)([^\n]*?)\1/g, "$2")
        .replace(/(?<![\w*])([*_])([^\n*_]+?)\1(?![\w*])/g, "$2")
        .replace(/~~([^\n~]+?)~~/g, "$1");
      out = out.split(/\r?\n/).map((line) => {
        if (/^\s*\|.*\|\s*$/.test(line)) {
          if (/^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(line)) return "";
          return line.trim().replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim()).join("  ");
        }
        return line;
      }).join("\n");
      return out.replace(/\n{3,}/g, "\n\n").trim();
    }],
    "csv-json": ["Turned the CSV into JSON.", (text) => {
      const raw = text.trim();
      if (!raw) throw new Error("paste some CSV with a header row first");
      const firstLine = raw.split(/\r?\n/)[0];
      const delimiter = firstLine.includes("\t") ? "\t" : firstLine.includes(";") && !firstLine.includes(",") ? ";" : ",";
      const rows = [];
      let row = [], field = "", quoted = false;
      for (let i = 0; i < raw.length; i += 1) {
        const ch = raw[i];
        if (quoted) {
          if (ch === '"') {
            if (raw[i + 1] === '"') { field += '"'; i += 1; } else quoted = false;
          } else field += ch;
        } else if (ch === '"' && field === "") quoted = true;
        else if (ch === delimiter) { row.push(field); field = ""; }
        else if (ch === "\n" || ch === "\r") {
          if (ch === "\r" && raw[i + 1] === "\n") i += 1;
          row.push(field); field = "";
          if (row.some((value) => value !== "")) rows.push(row);
          row = [];
        } else field += ch;
      }
      if (quoted) throw new Error("there is an unclosed quote in the CSV");
      if (field !== "" || row.length) { row.push(field); if (row.some((value) => value !== "")) rows.push(row); }
      if (!rows.length) throw new Error("there is no CSV to turn into JSON");
      const headers = [];
      rows[0].forEach((value, i) => {
        const base = String(value || "").trim() || `column${i + 1}`;
        let name = base, n = 2;
        while (headers.some((header) => header.toLowerCase() === name.toLowerCase())) { name = `${base}_${n}`; n += 1; }
        headers.push(name);
      });
      const records = rows.slice(1).map((values) => {
        const record = {};
        headers.forEach((header, i) => { record[header] = values[i] !== undefined ? values[i] : ""; });
        return record;
      });
      return JSON.stringify(records, null, 2);
    }],
    "json-csv": ["Turned the JSON into CSV.", (text) => {
      let data;
      try { data = JSON.parse(text); } catch (error) { throw new Error(`that is not valid JSON (${error.message})`); }
      const cell = (value) => {
        if (value === null || value === undefined) return "";
        const out = typeof value === "object" ? JSON.stringify(value) : String(value);
        return /[",\r\n]/.test(out) ? `"${out.replace(/"/g, '""')}"` : out;
      };
      let header, rows;
      if (Array.isArray(data)) {
        if (!data.length) throw new Error("there is no JSON data to turn into CSV");
        if (Array.isArray(data[0])) {
          header = data[0].map((value) => String(value));
          rows = data.slice(1).map((values) => header.map((_, i) => values[i]));
        } else if (data.every((item) => item && typeof item === "object" && !Array.isArray(item))) {
          const columns = [], seen = new Set();
          data.forEach((item) => Object.keys(item).forEach((key) => { if (!seen.has(key)) { seen.add(key); columns.push(key); } }));
          header = columns;
          rows = data.map((item) => columns.map((key) => item[key]));
        } else throw new Error("use a JSON array of objects or an array of rows");
      } else if (data && typeof data === "object") {
        header = Object.keys(data);
        rows = [header.map((key) => data[key])];
      } else throw new Error("use a JSON array of objects or an array of rows");
      return [header.map(cell).join(","), ...rows.map((values) => values.map(cell).join(","))].join("\n");
    }],
    alternating: ["Changed to alternating case.", (text) => {
      let letters = 0;
      return Array.from(text).map((ch) => {
        if (!/[A-Za-z]/.test(ch)) return ch;
        const out = letters % 2 ? ch.toUpperCase() : ch.toLowerCase();
        letters += 1;
        return out;
      }).join("");
    }],
    "split-camel": ["Split camelCase and PascalCase into words.", (text) => text
      .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
      .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
      .replace(/[_-]+/g, " ")
      .replace(/\s+/g, " ")
      .trim()],
    "duplicate-lines": ["Duplicated every line.", (text) => lines(text).flatMap((line) => [line, line]).join("\n")],
    "bullet-lines": ["Made a bullet list.", (text) => {
      const out = lines(text).filter((line) => line.trim()).map((line) => `- ${line.trim()}`);
      if (!out.length) throw new Error("there are no lines to turn into bullets");
      return out.join("\n");
    }],
    "remove-urls": ["Removed web links.", (text) => {
      const out = text.replace(/https?:\/\/[^\s<>"'`]+/gi, "").replace(/[ \t]{2,}/g, " ").replace(/[ \t]+$/gm, "").trim();
      if (out === text.trim()) throw new Error("there are no http or https links in the text");
      return out;
    }],
    "remove-emails": ["Removed email addresses.", (text) => {
      const out = text.replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "").replace(/[ \t]{2,}/g, " ").replace(/[ \t]+$/gm, "").trim();
      if (out === text.trim()) throw new Error("there are no email addresses in the text");
      return out;
    }],
    "sort-words-length": ["Sorted every word from shortest to longest.", (text) => words(text).sort((a, b) => a.length - b.length || a.localeCompare(b, undefined, { sensitivity: "base" })).join(" ")],
    "sum-numbers": ["Added up every number.", (text) => {
      const found = (text.match(/-?\d+(?:[.,]\d+)?/g) || []).map((raw) => Number(raw.replace(",", ".")));
      if (!found.length) throw new Error("there are no numbers to add up");
      const total = found.reduce((sum, value) => sum + value, 0);
      return `${found.length} number${found.length === 1 ? "" : "s"}\nSum: ${Number.isInteger(total) ? total : Number(total.toFixed(6))}`;
    }],
    "trim-end": ["Removed trailing spaces from every line.", (text) => lines(text).map((line) => line.replace(/[ \t]+$/g, "")).join("\n")],
    "strip-invisible": ["Removed invisible characters.", (text) => text.replace(/[\u200B-\u200D\u2060\uFEFF\u00AD\u00A0]/g, (ch) => ch === "\u00A0" ? " " : "")],
    "text-hex": ["Turned the text into hex bytes.", (text) => Array.from(new TextEncoder().encode(text)).map((byte) => byte.toString(16).padStart(2, "0")).join(" ")],
    "hex-text": ["Turned hex bytes back into text.", (text) => {
      const clean = text.replace(/0x/gi, "").replace(/[\s,;:]+/g, "");
      if (!clean || !/^[0-9a-f]+$/i.test(clean) || clean.length % 2) throw new Error("use an even number of hex digits, like 4e 65 62 75 6c 61");
      const bytes = new Uint8Array(clean.length / 2);
      for (let i = 0; i < bytes.length; i += 1) bytes[i] = parseInt(clean.slice(i * 2, i * 2 + 2), 16);
      try { return new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
      catch { throw new Error("those bytes are not valid UTF-8 text"); }
    }],
    "swap-case": ["Swapped upper and lower case.", (text) => Array.from(text).map((ch) => ch === ch.toUpperCase() ? ch.toLowerCase() : ch.toUpperCase()).join("")],
    "remove-digits": ["Removed every digit.", (text) => {
      const out = text.replace(/[0-9]/g, "");
      if (out === text) throw new Error("there are no digits in the text");
      return out;
    }],
    "extract-quoted": ["Kept the text inside quotes.", (text) => {
      const found = [];
      const pattern = /"([^"\n]*)"|'([^'\n]*)'|“([^”\n]*)”/g;
      let match;
      while ((match = pattern.exec(text))) found.push(match[1] ?? match[2] ?? match[3]);
      if (!found.length) throw new Error("there are no quoted words or sentences in the text");
      return found.join("\n");
    }],
    "json-escape": ["Escaped the text for a JSON string.", (text) => JSON.stringify(text)],
    "json-unescape": ["Read a JSON string back into text.", (text) => {
      const clean = text.trim();
      if (!clean) throw new Error("paste an escaped JSON string first");
      const input = clean.startsWith('"') && clean.endsWith('"') ? clean : `"${clean}"`;
      try {
        const out = JSON.parse(input);
        if (typeof out !== "string") throw new Error("not a string");
        return out;
      } catch (error) {
        throw new Error("that is not a valid escaped JSON string");
      }
    }],
    "unicode-escape": ["Escaped every non-ASCII or control character as \\uXXXX.", (text) => Array.from(text).map((ch) => {
      const code = ch.codePointAt(0);
      if (code > 0xffff) {
        const high = Math.floor((code - 0x10000) / 0x400) + 0xd800;
        const low = ((code - 0x10000) % 0x400) + 0xdc00;
        return "\\u" + high.toString(16).padStart(4, "0") + "\\u" + low.toString(16).padStart(4, "0");
      }
      if (code < 0x20 || code > 0x7e) return "\\u" + code.toString(16).padStart(4, "0");
      return ch;
    }).join("")],
    "unicode-unescape": ["Turned \\uXXXX escapes back into characters.", (text) => {
      if (!/\\u\{[0-9a-fA-F]+\}|\\u[0-9a-fA-F]{4}/.test(text)) throw new Error("there is no \\u escape like \\u00e9 in the text");
      return text.replace(/\\u\{([0-9a-fA-F]+)\}|\\u([0-9a-fA-F]{4})/g, (_, braced, short) => String.fromCodePoint(parseInt(braced ?? short, 16)));
    }],
    "natural-sort": ["Sorted the lines naturally, so 2 comes before 10.", (text) => lines(text).map((line, i) => ({ line, i })).sort((a, b) => a.line.localeCompare(b.line, undefined, { numeric: true, sensitivity: "base" }) || a.i - b.i).map((one) => one.line).join("\n")],
    "sort-last-word": ["Sorted the lines by their last word.", (text) => lines(text).map((line, i) => {
      const bits = line.trim().split(/\s+/);
      const last = bits.length ? bits[bits.length - 1] : "";
      return { line, last, i };
    }).sort((a, b) => a.last.localeCompare(b.last, undefined, { sensitivity: "base" }) || a.i - b.i).map((one) => one.line).join("\n")],
    "reverse-each-line": ["Reversed every line on its own.", (text) => lines(text).map((line) => Array.from(line).reverse().join("")).join("\n")],
    "trim-start": ["Removed leading spaces from every line.", (text) => lines(text).map((line) => line.replace(/^[ \t]+/g, "")).join("\n")],
    "strip-ascii": ["Kept only plain ASCII characters and line breaks.", (text) => text.replace(/[^\x09\x0A\x0D\x20-\x7E]/g, "")],
    "extract-times": ["Kept only the times, like 13:45 or 9:30 PM.", (text) => {
      const found = text.match(/\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:\s?[ap]\.?m\.?)?\b/gi) || [];
      if (!found.length) throw new Error("there are no times like 13:45 in the text");
      return found.join("\n");
    }],
    "base32-encode": ["Encoded the text as Base32.", (text) => {
      const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
      const bytes = new TextEncoder().encode(text);
      let buffer = 0, bits = 0, out = "";
      for (const byte of bytes) {
        buffer = (buffer << 8) | byte;
        bits += 8;
        while (bits >= 5) {
          bits -= 5;
          out += alphabet[(buffer >> bits) & 31];
        }
        buffer &= (1 << bits) - 1;
      }
      if (bits > 0) out += alphabet[(buffer << (5 - bits)) & 31];
      while (out.length % 8) out += "=";
      return out;
    }],
    "base32-decode": ["Decoded the Base32 back into text.", (text) => {
      const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
      const clean = text.replace(/\s+/g, "").replace(/=+$/, "").toUpperCase();
      if (!clean || !/^[A-Z2-7]+$/.test(clean)) throw new Error("use Base32 letters A to Z and 2 to 7");
      let buffer = 0, bits = 0;
      const bytes = [];
      for (const ch of clean) {
        buffer = (buffer << 5) | alphabet.indexOf(ch);
        bits += 5;
        if (bits >= 8) {
          bits -= 8;
          bytes.push((buffer >> bits) & 255);
        }
        buffer &= (1 << bits) - 1;
      }
      return new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(bytes));
    }],
    "csv-md": ["Turned the CSV into a Markdown table.", (text) => {
      const raw = text.trim();
      if (!raw) throw new Error("paste some CSV with a header row first");
      const firstLine = raw.split(/\r?\n/)[0];
      const sep = firstLine.includes("\t") ? "\t" : firstLine.includes(";") && !firstLine.includes(",") ? ";" : ",";
      const rows = [];
      let row = [], field = "", quoted = false;
      for (let i = 0; i < raw.length; i += 1) {
        const ch = raw[i];
        if (quoted) {
          if (ch === '"') {
            if (raw[i + 1] === '"') { field += '"'; i += 1; } else quoted = false;
          } else field += ch;
        } else if (ch === '"' && field === "") quoted = true;
        else if (ch === sep) { row.push(field.trim()); field = ""; }
        else if (ch === "\n" || ch === "\r") {
          if (ch === "\r" && raw[i + 1] === "\n") i += 1;
          row.push(field.trim()); field = "";
          if (row.some((cell) => cell !== "")) rows.push(row);
          row = [];
        } else field += ch;
      }
      if (quoted) throw new Error("there is an unclosed quote");
      row.push(field.trim());
      if (row.some((cell) => cell !== "")) rows.push(row);
      if (rows.length < 2) throw new Error("include a header row and at least one data row");
      const width = Math.max(...rows.map((r) => r.length));
      const cell = (value) => String(value ?? "").trim().replace(/\|/g, "\\|").replace(/\r?\n/g, "<br>");
      const padded = rows.map((r) => [...r, ...Array(width - r.length).fill("")].map(cell));
      const out = [`| ${padded[0].join(" | ")} |`, `| ${padded[0].map(() => "---").join(" | ")} |`];
      padded.slice(1).forEach((r) => out.push(`| ${r.join(" | ")} |`));
      return out.join("\n");
    }],
    "binary-encode": ["Turned the text into 8-bit binary bytes.", (text) => Array.from(new TextEncoder().encode(text)).map((byte) => byte.toString(2).padStart(8, "0")).join(" ")],
    "binary-decode": ["Turned the binary back into text.", (text) => {
      const bits = text.replace(/\s+/g, "");
      if (!bits || !/^[01]+$/.test(bits) || bits.length % 8) throw new Error("use groups of 8 bits, like 01001110 01100101");
      const bytes = new Uint8Array(bits.length / 8);
      for (let i = 0; i < bytes.length; i += 1) bytes[i] = parseInt(bits.slice(i * 8, i * 8 + 8), 2);
      return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    }],
  };

  box.addEventListener("input", stats);
  document.querySelectorAll("[data-tool]").forEach((button) => button.addEventListener("click", () => {
    const job = jobs[button.dataset.tool];
    if (job) apply(job[0], job[1]);
  }));

  const find = one("tool-find"), replace = one("tool-replace"), match = one("tool-match");
  const replaceButton = one("tool-replace-all");
  if (replaceButton) replaceButton.addEventListener("click", () => {
    const wanted = find.value;
    if (!wanted) {
      say("Type what to look for first.");
      find.focus();
      return;
    }
    const withWhat = replace.value;
    const before = box.value;
    let after, count = 0;
    if (match && match.checked) {
      const parts = before.split(wanted);
      count = parts.length - 1;
      after = parts.join(withWhat);
    } else {
      const safe = wanted.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      after = before.replace(new RegExp(safe, "gi"), () => { count += 1; return withWhat; });
    }
    if (!count) {
      say(`Nothing matched "${wanted}".`);
      return;
    }
    remember();
    set(after, `Replaced ${count} ${count === 1 ? "match" : "matches"}.`);
  });

  const copyText = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch { return false; }
  };

  const copyButton = one("tool-copy");
  if (copyButton) copyButton.addEventListener("click", async () => {
    if (!box.value) {
      say("Nothing to copy yet.");
      return;
    }
    say((await copyText(box.value)) ? "Copied the text." : "Could not copy it. Select the text and copy it by hand.");
  });

  const downloadButton = one("tool-download");
  if (downloadButton) downloadButton.addEventListener("click", () => {
    const blob = new Blob([box.value], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "text-tools.txt";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    say("Saved text-tools.txt from this tab.");
  });

  if (undoButton) undoButton.addEventListener("click", () => {
    if (!past.length) return;
    box.value = past.pop();
    stats();
    say("Undone.");
    box.focus();
  });

  const sampleButton = one("tool-sample");
  if (sampleButton) sampleButton.addEventListener("click", () => {
    remember();
    set(SAMPLE, "A sample is in the box. Try the buttons below.");
  });

  const clearButton = one("tool-clear");
  if (clearButton) clearButton.addEventListener("click", () => {
    if (!box.value) return;
    remember();
    set("", "Cleared. Undo brings it back.");
  });

  const hashBox = one("tool-hash"), hashOut = one("tool-hash-out");
  const makeHash = async (algo) => {
    if (!box.value) {
      say("Type some text first.");
      return;
    }
    if (!window.crypto || !window.crypto.subtle) {
      say("This browser only makes hashes on https pages. The Checksums app in NebulaMapper does the same on your PC.");
      return;
    }
    try {
      const bytes = new TextEncoder().encode(box.value);
      const digest = new Uint8Array(await crypto.subtle.digest(algo, bytes));
      const hex = [...digest].map((byte) => byte.toString(16).padStart(2, "0")).join("");
      if (hashOut) hashOut.textContent = hex;
      if (hashBox) hashBox.hidden = false;
      say(`${algo} of your text is ready.`);
    } catch {
      say("Your browser could not make that hash. Try another one.");
    }
  };
  document.querySelectorAll("[data-hash]").forEach((button) => button.addEventListener("click", () => makeHash(button.dataset.hash)));
  const hashCopy = one("tool-hash-copy");
  if (hashCopy) hashCopy.addEventListener("click", async () => {
    if (!hashOut || !hashOut.textContent) return;
    say((await copyText(hashOut.textContent)) ? "Copied the hash." : "Could not copy the hash.");
  });

  stats();
})();
