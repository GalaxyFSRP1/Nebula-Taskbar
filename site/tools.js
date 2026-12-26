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
