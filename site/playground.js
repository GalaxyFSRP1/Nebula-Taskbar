// Playground: tabs for the 28 browser demos, from Compare texts and Picture lab to Table lab, Chart lab, Vision lab and Lorem lab.
(() => {
  const one = (name) => document.querySelector(name);
  const every = (name) => [...document.querySelectorAll(name)];
  const copy = async (text) => { try { await navigator.clipboard.writeText(text); return true; } catch { return false; } };

  // ---- tabs
  const tabs = every(".play-tabs [data-play]");
  const panels = every(".play-panel");
  if (tabs.length && panels.length) {
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const pick = (key, bring = false) => {
      tabs.forEach((tab) => {
        const on = tab.dataset.play === key;
        tab.setAttribute("aria-selected", String(on));
        tab.tabIndex = on ? 0 : -1;
        if (on && bring) tab.scrollIntoView({ block: "nearest", inline: "center", behavior: calm ? "auto" : "smooth" });
      });
      panels.forEach((panel) => { panel.hidden = panel.id !== `play-${key}`; });
    };
    const show = (tab) => {
      pick(tab.dataset.play, true);
      history.replaceState(null, "", `#play-${tab.dataset.play}`);
    };
    tabs.forEach((tab) => tab.addEventListener("click", () => show(tab)));
    tabs.forEach((tab, i) => tab.addEventListener("keydown", (event) => {
      const open = tabs.filter((item) => !item.hidden);
      const here = open.indexOf(tab);
      let next = -1;
      if (event.key === "ArrowRight") next = open[(here + 1) % open.length];
      else if (event.key === "ArrowLeft") next = open[(here - 1 + open.length) % open.length];
      else if (event.key === "Home") next = open[0];
      else if (event.key === "End") next = open[open.length - 1];
      if (!next || next === tab) return;
      event.preventDefault();
      next.focus();
      show(next);
    }));
    const fromHash = location.hash.replace(/^#play-/, "");
    pick(tabs.some((tab) => tab.dataset.play === fromHash) ? fromHash : tabs[0].dataset.play);
  }

  // ---- Rename files
  const renList = one("#ren-list");
  if (renList) {
    const val = (id) => { const el = one(`#${id}`); return el ? el.value : ""; };
    const flag = (id) => { const el = one(`#${id}`); return Boolean(el && el.checked); };
    const BAD = /[<>:"/\\|?*\x00-\x1f]/;
    const RESERVED = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$/i;
    const out = one("#ren-out"), notes = one("#ren-said");
    const escapeRe = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const draw = () => {
      const names = renList.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
      const rule = {
        find: val("ren-find"), replace: val("ren-replace"), prefix: val("ren-prefix"), suffix: val("ren-suffix"),
        ext: val("ren-ext").replace(/^\.+/, ""), style: val("ren-case"), match: flag("ren-match"),
        number: flag("ren-number"), start: Math.max(1, parseInt(val("ren-start"), 10) || 1), digits: parseInt(val("ren-digits"), 10) || 0,
      };
      const ordered = names.map((name, i) => ({ name, i })).sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()) || a.i - b.i).map((x) => x.name);
      const pairs = ordered.map((name, index) => {
        const dot = name.lastIndexOf(".");
        const stem0 = dot > 0 ? name.slice(0, dot) : name;
        const ext0 = dot > 0 ? name.slice(dot) : "";
        let stem = stem0;
        if (rule.find) {
          if (rule.match) stem = stem.split(rule.find).join(rule.replace);
          else stem = stem.replace(new RegExp(escapeRe(rule.find), "gi"), () => rule.replace);
        }
        if (rule.style === "lowercase") stem = stem.toLowerCase();
        else if (rule.style === "UPPERCASE") stem = stem.toUpperCase();
        else if (rule.style === "Capitalize words") stem = stem.split(" ").map((part) => part.slice(0, 1).toUpperCase() + part.slice(1).toLowerCase()).join(" ");
        stem = `${rule.prefix}${stem}${rule.suffix}`;
        if (rule.number) {
          const n = rule.start + index;
          stem += rule.digits > 0 ? String(n).padStart(rule.digits, "0") : String(n);
        }
        const ext = rule.ext ? `.${rule.ext}` : ext0;
        return [name, stem + ext];
      });
      const changed = pairs.filter(([old, now]) => old !== now);
      const seen = new Map();
      let problem = "";
      changed.forEach(([old, now]) => {
        if (!now || now === "." || now === "..") problem ||= "A new name would be empty. Check the find and replace.";
        else if (BAD.test(now)) problem ||= 'A name cannot contain any of: < > : " / \\ | ? *';
        else if (/[ .]$/.test(now)) problem ||= "A name cannot end with a space or a dot.";
        else if (RESERVED.test(now)) problem ||= `"${now}" is a reserved name on Windows. Choose another.`;
        const key = now.toLowerCase();
        if (seen.has(key)) problem ||= `Two files would both be called "${now}". Change the rule.`;
        seen.set(key, old);
        if (pairs.some(([other]) => other !== old && other.toLowerCase() === key)) problem ||= `"${now}" already exists in this list. Change the rule.`;
      });
      out.replaceChildren();
      pairs.slice(0, 80).forEach(([old, now]) => {
        const li = document.createElement("li");
        if (old !== now && (problem && (BAD.test(now) || seen.get(now.toLowerCase()) !== old))) li.className = "bad";
        const a = document.createElement("span"); a.textContent = old;
        const arrow = document.createElement("i"); arrow.textContent = "\u2192";
        const b = document.createElement("span"); b.textContent = now;
        li.append(a, arrow, b);
        out.append(li);
      });
      if (pairs.length > 80) {
        const more = document.createElement("li");
        more.textContent = `... and ${pairs.length - 80} more`;
        out.append(more);
      }
      if (notes) {
        if (!names.length) notes.textContent = "Type a few file names above, one on each line, or use the sample.";
        else if (problem) notes.textContent = problem;
        else notes.textContent = `${names.length} ${names.length === 1 ? "file" : "files"} \u00b7 ${changed.length ? `${changed.length} ${changed.length === 1 ? "name" : "names"} would change` : "no names would change yet"}. Nothing on your PC is touched.`;
      }
    };
    ["ren-list", "ren-find", "ren-replace", "ren-prefix", "ren-suffix", "ren-ext", "ren-case", "ren-start", "ren-digits"].forEach((id) => {
      const el = one(`#${id}`);
      if (el) el.addEventListener(el.tagName === "SELECT" ? "change" : "input", draw);
    });
    every("#ren-match, #ren-number").forEach((el) => el.addEventListener("change", draw));
    draw();
  }

  // ---- Checksums on a file you pick
  const sumFile = one("#sum-file");
  if (sumFile) {
    const drop = one("#sum-drop"), pick = one("#sum-pick"), nameView = one("#sum-name");
    const out = one("#sum-out"), said = one("#sum-said"), expect = one("#sum-expect"), verdict = one("#sum-verdict");
    let hashes = {};
    const sizes = (n) => {
      if (n < 1024) return `${n} B`;
      const units = ["KB", "MB", "GB", "TB"];
      let value = n, i = -1;
      do { value /= 1024; i += 1; } while (value >= 1024 && i < units.length - 1);
      return `${value.toFixed(1)} ${units[i]}`;
    };
    const check = () => {
      if (!verdict) return;
      const given = (expect.value || "").replace(/[\s:-]/g, "").toLowerCase();
      if (!given) { verdict.textContent = "Paste the checksum someone gave you to see whether it matches."; return; }
      if (!/^[0-9a-f]+$/.test(given)) { verdict.textContent = "A checksum only has the letters a to f and the numbers 0 to 9."; return; }
      const which = { 40: "SHA-1", 64: "SHA-256", 128: "SHA-512" }[given.length];
      if (!which) { verdict.textContent = "That is not the right length for SHA-1, SHA-256 or SHA-512. (MD5 is in the Checksums app.)"; return; }
      if (!hashes[which]) { verdict.textContent = `Choose a file first, then its ${which} appears here.`; return; }
      verdict.textContent = hashes[which] === given ? `It matches the ${which} of this file.` : `It does not match the ${which} of this file.`;
    };
    const take = async (file) => {
      if (!file) return;
      if (nameView) nameView.textContent = `${file.name} \u00b7 ${sizes(file.size)}`;
      out.replaceChildren();
      hashes = {};
      if (expect) { expect.value = ""; }
      check();
      if (!window.crypto || !window.crypto.subtle) {
        said.textContent = "This browser only makes hashes on https pages. The Checksums app in NebulaMapper works on your PC.";
        return;
      }
      if (file.size > 300 * 1024 * 1024) {
        said.textContent = "That file is over 300 MB. The Checksums app in NebulaMapper can read files of any size.";
        return;
      }
      said.textContent = "Reading the file...";
      try {
        const bytes = await file.arrayBuffer();
        for (const algo of ["SHA-256", "SHA-1", "SHA-512"]) {
          const digest = new Uint8Array(await crypto.subtle.digest(algo, bytes));
          const hex = [...digest].map((byte) => byte.toString(16).padStart(2, "0")).join("");
          hashes[algo] = hex;
          const row = document.createElement("div");
          row.className = "sum-row";
          const label = document.createElement("b"); label.textContent = algo;
          const code = document.createElement("code"); code.textContent = hex;
          const button = document.createElement("button"); button.type = "button"; button.className = "tool-btn"; button.textContent = "Copy";
          button.addEventListener("click", async () => { said.textContent = (await copy(hex)) ? `Copied the ${algo}.` : "Could not copy it."; });
          row.append(label, code, button);
          out.append(row);
        }
        said.textContent = "Read on this PC. Nothing was uploaded.";
        check();
      } catch {
        said.textContent = "Could not read that file.";
      }
    };
    if (pick) pick.addEventListener("click", () => sumFile.click());
    if (drop) {
      drop.addEventListener("click", () => sumFile.click());
      drop.addEventListener("dragover", (event) => { event.preventDefault(); drop.classList.add("over"); });
      drop.addEventListener("dragleave", () => drop.classList.remove("over"));
      drop.addEventListener("drop", (event) => {
        event.preventDefault();
        drop.classList.remove("over");
        take(event.dataTransfer.files[0]);
      });
    }
    sumFile.addEventListener("change", () => { take(sumFile.files[0]); sumFile.value = ""; });
    if (expect) expect.addEventListener("input", check);
    check();
  }

  // ---- Speed reader
  const readBox = one("#read-text");
  if (readBox) {
    const stage = one("#read-stage"), wordView = one("#read-word"), fill = one("#read-fill"), foot = one("#read-foot");
    const go = one("#read-go"), back = one("#read-back"), restart = one("#read-restart");
    const speed = one("#read-wpm"), speedOut = one("#read-wpm-out");
    let words = [], at = 0, running = false, timer = 0, wpm = Math.max(100, parseInt(speed.value, 10) || 300);
    const pivot = (word) => {
      const clean = word.replace(/[^\p{L}\p{N}_]/gu, "");
      if (!clean.length) return 0;
      const want = clean.length > 3 ? Math.floor(clean.length / 3) : Math.floor(clean.length / 2);
      let seen = 0;
      let index = 0;
      for (const char of word) {
        if (/[\p{L}\p{N}_]/u.test(char)) {
          if (seen === want) return index;
          seen += 1;
        }
        index += char.length;
      }
      return Math.min(index, word.length - 1);
    };
    const left = () => {
      const sec = Math.max(0, Math.round((words.length - at) * 60 / Math.max(100, wpm)));
      if (sec < 60) return `${sec} sec`;
      return `${Math.floor(sec / 60)} min ${String(sec % 60).padStart(2, "0")} sec`;
    };
    const show = (empty = false) => {
      wordView.replaceChildren();
      if (!words.length) {
        wordView.textContent = "Ready";
      } else if (empty) {
        wordView.textContent = "Done";
      } else {
        const word = words[Math.min(at, words.length - 1)];
        const cut = pivot(word);
        const a = document.createElement("span"); a.textContent = word.slice(0, cut);
        const b = document.createElement("b"); b.textContent = word.slice(cut, cut + 1);
        const c = document.createElement("span"); c.textContent = word.slice(cut + 1);
        wordView.append(a, b, c);
      }
      fill.style.width = `${words.length ? Math.round(100 * Math.min(at + (empty ? 0 : 1), words.length) / words.length) : 0}%`;
      if (foot) {
        if (!words.length) foot.textContent = "Paste some text above and press Start.";
        else if (empty) foot.textContent = `Finished. ${words.length} words at ${wpm} a minute.`;
        else foot.textContent = `Word ${Math.min(at + 1, words.length)} of ${words.length} \u00b7 ${left()} left at ${wpm} a minute`;
      }
      go.textContent = running ? "Pause" : (at > 0 && at < words.length ? "Continue" : "Start");
    };
    const stop = () => { running = false; clearTimeout(timer); };
    const schedule = () => {
      clearTimeout(timer);
      if (running) timer = setTimeout(tick, Math.max(25, Math.round(60000 / Math.max(100, wpm))));
    };
    const tick = () => {
      if (!running) return;
      at += 1;
      if (at >= words.length) {
        stop();
        at = words.length;
        show(true);
        return;
      }
      show();
      schedule();
    };
    const load = () => {
      stop();
      words = readBox.value.trim() ? readBox.value.trim().split(/\s+/) : [];
      at = 0;
      show();
    };
    readBox.addEventListener("input", load);
    speed.addEventListener("input", () => {
      wpm = Math.max(100, parseInt(speed.value, 10) || 300);
      if (speedOut) speedOut.textContent = `${wpm} a minute`;
      if (running) schedule();
      show();
    });
    go.addEventListener("click", () => {
      if (!words.length) { readBox.focus(); return; }
      if (running) {
        stop();
        show();
        return;
      }
      if (at >= words.length) at = 0;
      running = true;
      show();
      schedule();
    });
    stage.addEventListener("click", () => go.click());
    if (back) back.addEventListener("click", () => {
      stop();
      at = Math.max(0, Math.min(words.length - 1, at - 1));
      show();
    });
    if (restart) restart.addEventListener("click", () => { stop(); at = 0; show(); });
    load();
  }

  // ---- Theme lab
  const labA = one("#lab-a");
  if (labA) {
    const inputs = [labA, one("#lab-b"), one("#lab-c")];
    const preview = one("#lab-preview"), contrast = one("#lab-contrast"), said = one("#lab-said");
    let colors = ["#2eb4ff", "#8a5ae0", "#ff2a55"];
    const rootStyle = getComputedStyle(document.documentElement);
    ["--a", "--b", "--c"].forEach((name, i) => {
      const value = rootStyle.getPropertyValue(name).trim().toLowerCase();
      if (/^#[0-9a-f]{6}$/.test(value)) colors[i] = value;
    });
    const lum = (hex) => {
      const value = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
      return 0.2126 * value[0] + 0.7152 * value[1] + 0.0722 * value[2];
    };
    const ratio = (a, b) => {
      const one = lum(a), two = lum(b);
      return (Math.max(one, two) + 0.05) / (Math.min(one, two) + 0.05);
    };
    const hex = (h, s, l) => {
      const part = (n) => {
        const k = (n + h * 12) % 12;
        const value = l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1));
        return Math.round(value * 255).toString(16).padStart(2, "0");
      };
      return `#${part(0)}${part(8)}${part(4)}`;
    };
    const drawContrast = () => {
      if (!contrast) return;
      contrast.replaceChildren();
      ["Start", "Middle", "End"].forEach((label, i) => {
        const value = ratio(colors[i], "#04060f");
        const row = document.createElement("div");
        const swatch = document.createElement("i"); swatch.style.background = colors[i];
        const name = document.createElement("span"); name.textContent = label;
        const number = document.createElement("b"); number.textContent = `${value.toFixed(1)} : 1`;
        const badge = document.createElement("em");
        badge.textContent = value >= 7 ? "AAA" : value >= 4.5 ? "AA" : value >= 3 ? "AA large" : "Low";
        row.append(swatch, name, number, badge);
        contrast.append(row);
      });
    };
    const paint = () => {
      inputs.forEach((input, i) => { if (input) input.value = colors[i]; });
      if (preview) ["--la", "--lb", "--lc"].forEach((name, i) => preview.style.setProperty(name, colors[i]));
      drawContrast();
    };
    inputs.forEach((input, i) => input && input.addEventListener("input", () => { colors[i] = input.value.toLowerCase(); paint(); }));
    paint();
    const dice = one("#lab-dice");
    if (dice) dice.addEventListener("click", () => {
      const start = Math.random(), step = (Math.random() < 0.5 ? -1 : 1) * (0.09 + Math.random() * 0.11);
      colors = [0, 1, 2].map((i) => hex((start + step * i + 1) % 1, 0.92, 0.6));
      paint();
      if (said) said.textContent = "A new mix, built around one color.";
    });
    const use = one("#lab-use");
    if (use) use.addEventListener("click", () => {
      ["--a", "--b", "--c"].forEach((name, i) => document.documentElement.style.setProperty(name, colors[i]));
      try { localStorage.setItem("theme", colors.join(" ")); } catch { /* private window */ }
      if (said) said.textContent = "Applied to this page and remembered for the next one.";
    });
    const css = one("#lab-css");
    if (css) css.addEventListener("click", async () => {
      const text = `:root {\n  --a: ${colors[0]};\n  --b: ${colors[1]};\n  --c: ${colors[2]};\n}`;
      if (said) said.textContent = (await copy(text)) ? "Copied the CSS variables." : text;
    });
    const code = one("#lab-code");
    if (code) code.addEventListener("click", async () => {
      const text = `Nebula:${colors.map((color) => color.slice(1).toUpperCase()).join("-")}`;
      if (said) said.textContent = (await copy(text)) ? "Copied the theme code for the app." : text;
    });
    const link = one("#lab-link");
    if (link) link.addEventListener("click", async () => {
      const target = new URL("themes.html", location.href).href;
      const url = `${target}#theme=${colors.map((color) => color.slice(1).toLowerCase()).join("-")}`;
      if (said) said.textContent = (await copy(url)) ? "Copied a link to these colors on the Themes page." : url;
    });
  }
  // ---- Regex lab
  const rxPattern = one("#rx-pattern");
  if (rxPattern) {
    const rxText = one("#rx-text"), rxView = one("#rx-view"), rxList = one("#rx-list"), rxSaid = one("#rx-said");
    const rxGo = one("#rx-go"), rxCopy = one("#rx-copy"), rxClear = one("#rx-clear"), rxReplace = one("#rx-replace");
    let rxMatches = [];
    const rxFlags = () => (one("#rx-i") && one("#rx-i").checked ? "i" : "")
      + (one("#rx-m") && one("#rx-m").checked ? "m" : "")
      + (one("#rx-s") && one("#rx-s").checked ? "s" : "") + "g";
    const rxSay = (text, bad = false) => {
      if (!rxSaid) return;
      rxSaid.textContent = text;
      rxSaid.classList.toggle("bad", bad);
    };
    const rxQuote = (value) => {
      const clean = String(value ?? "").replace(/\r?\n/g, "\\n").replace(/\t/g, "\\t");
      const cut = clean.length > 70 ? `${clean.slice(0, 69)}…` : clean;
      return JSON.stringify(cut);
    };
    const rxDraw = () => {
      const pattern = rxPattern.value, text = rxText.value;
      rxMatches = [];
      rxView.replaceChildren();
      rxList.textContent = "";
      if (!pattern) {
        rxView.textContent = text;
        rxSay("Type a pattern above, or pick a pattern idea. Your text stays in this tab.");
        return;
      }
      let re;
      try {
        re = new RegExp(pattern, rxFlags());
      } catch (error) {
        rxView.textContent = text;
        rxSay(`Pattern error: ${error.message}`, true);
        return;
      }
      let last = 0;
      try {
        for (const match of text.matchAll(re)) {
          if (rxMatches.length >= 300) break;
          rxMatches.push(match);
          if (match.index > last) rxView.append(text.slice(last, match.index));
          if (match[0].length) {
            const mark = document.createElement("mark");
            mark.textContent = match[0];
            mark.title = `Match ${rxMatches.length}`;
            rxView.append(mark);
            last = match.index + match[0].length;
          } else {
            last = Math.max(last, match.index);
          }
        }
        if (last < text.length) rxView.append(text.slice(last));
      } catch (error) {
        rxSay(`Pattern error: ${error.message}`, true);
        return;
      }
      if (rxMatches.length) {
        const lines = rxMatches.slice(0, 120).map((match, i) => {
          const start = match.index, end = start + match[0].length;
          let line = `${i + 1}. ${rxQuote(match[0])}   at ${start} to ${end}`;
          const groups = match.slice(1).map((value, j) => `group ${j + 1} = ${rxQuote(value)}`);
          if (match.groups) Object.entries(match.groups).forEach(([name, value]) => groups.push(`${name} = ${rxQuote(value)}`));
          if (groups.length) line += `\n    ${groups.join("   ")}`;
          return line;
        });
        if (rxMatches.length > 120) lines.push(`… and ${rxMatches.length - 120} more. Copy matches copies all of them.`);
        rxList.textContent = lines.join("\n");
      }
      if (!text) rxSay("The pattern is ready. Paste some text above to see matches.");
      else if (!rxMatches.length) rxSay("No matches in this text.");
      else rxSay(`${rxMatches.length} ${rxMatches.length === 1 ? "match" : "matches"}${rxMatches.length >= 300 ? " (first 300 shown)" : ""}`);
    };
    rxPattern.addEventListener("input", rxDraw);
    rxText.addEventListener("input", rxDraw);
    every("#play-regex input[type=checkbox]").forEach((box) => box.addEventListener("change", rxDraw));
    every("#rx-presets button").forEach((button) => button.addEventListener("click", () => {
      rxPattern.value = button.dataset.rx || "";
      rxDraw();
      rxPattern.focus();
    }));
    if (rxGo) rxGo.addEventListener("click", () => {
      const pattern = rxPattern.value;
      if (!pattern) {
        rxSay("Type a pattern first.", true);
        rxPattern.focus();
        return;
      }
      const before = rxText.value;
      let count = 0, after;
      try {
        const flags = rxFlags();
        for (const _ of before.matchAll(new RegExp(pattern, flags))) count += 1;
        if (!count) {
          rxSay("Nothing matched, so nothing changed.");
          return;
        }
        after = before.replace(new RegExp(pattern, flags), rxReplace ? rxReplace.value : "");
      } catch (error) {
        rxSay(`Cannot replace: ${error.message}`, true);
        return;
      }
      rxText.value = after;
      rxDraw();
      rxSay(`Replaced ${count} ${count === 1 ? "match" : "matches"}.`);
    });
    if (rxCopy) rxCopy.addEventListener("click", async () => {
      if (!rxMatches.length) {
        rxSay("There are no matches to copy yet.");
        return;
      }
      const copied = await copy(rxMatches.map((match) => match[0]).join("\n"));
      rxSay(copied ? `Copied ${rxMatches.length} ${rxMatches.length === 1 ? "match" : "matches"}.` : "Could not copy the matches.");
    });
    if (rxClear) rxClear.addEventListener("click", () => {
      rxPattern.value = "";
      rxText.value = "";
      if (rxReplace) rxReplace.value = "";
      rxDraw();
      rxPattern.focus();
    });
    rxDraw();
  }

  // ---- Markdown lab
  const mdSource = one("#md-source");
  if (mdSource && window.NebulaMarkdown) {
    const mdPreview = one("#md-preview"), mdSaid = one("#md-said"), mdCopy = one("#md-copy"), mdSample = one("#md-sample"), mdClear = one("#md-clear");
    const SAMPLE = mdSource.defaultValue || mdSource.value;
    const mdDraw = () => {
      const text = mdSource.value;
      const html = window.NebulaMarkdown.render(text);
      mdPreview.innerHTML = html || '<p class="small">Nothing to preview yet. Start typing on the left.</p>';
      const words = text.trim() ? text.trim().split(/\s+/).length : 0;
      const heads = (text.match(/^\s{0,3}#{1,6}\s+/gm) || []).length;
      if (mdSaid) mdSaid.textContent = text.trim() ? `${words} ${words === 1 ? "word" : "words"} · ${text.length} characters · ${heads} ${heads === 1 ? "heading" : "headings"}. Nothing leaves this tab.` : "The preview updates as you type. Nothing leaves this tab.";
    };
    mdSource.addEventListener("input", mdDraw);
    if (mdCopy) mdCopy.addEventListener("click", async () => {
      const ok = await copy(window.NebulaMarkdown.render(mdSource.value));
      if (mdSaid) mdSaid.textContent = ok ? "Copied the HTML." : "Could not copy. Select the HTML and copy it by hand.";
    });
    if (mdSample) mdSample.addEventListener("click", () => { mdSource.value = SAMPLE; mdDraw(); mdSource.focus(); });
    if (mdClear) mdClear.addEventListener("click", () => { mdSource.value = ""; mdDraw(); mdSource.focus(); });
    mdDraw();
  }

  // ---- Typing test
  const tyInput = one("#ty-input");
  if (tyInput) {
    const tyWords = one("#ty-words"), tySaid = one("#ty-said"), tyTime = one("#ty-time"), tyWpm = one("#ty-wpm"), tyAcc = one("#ty-acc"), tyLeft = one("#ty-left"), tyStart = one("#ty-start"), tyRestart = one("#ty-restart");
    const WORDS = "about above across after again air along always answer around because before begin behind below better between blue book both bright bring build calm care carry change clean clear close cloud coffee cold common could course cover create dark deep different draw dream drive early earth easy else enough evening every family fast field find first follow forest found fresh friend future garden gentle given glass good great green group grow happy heard heavy hello help house human idea inside just keep kind know large later learn leave letter level light line listen little living long look made make many maybe meaning might mind minute money morning most mountain music name near need never night north note nothing number often only open other outside paper part people place plan plant point power present quiet quick rain read ready reason record remember right river road room round running same school sea second seem sentence shape share short should show side simple since sing small smile snow some sound space speak spend spring stand start still stone story strong study such summer sun sure table take talk teacher tell thank that their them then there these thing think this those thought three through time today together told tomorrow tree true under until very voice wait walk want warm watch water wave week well went were what when where which while white whole will wind winter with word work world would write year yellow young".split(/\s+/);
    let target = "", startedAt = 0, running = false, done = false, timer = 0, duration = 30;
    const makeText = (count) => Array.from({ length: count }, () => WORDS[Math.floor(Math.random() * WORDS.length)]).join(" ");
    const state = (typed) => {
      let correct = 0;
      for (let i = 0; i < Math.min(typed.length, target.length); i += 1) if (typed[i] === target[i]) correct += 1;
      return { correct, wrong: typed.length - correct };
    };
    const safeChar = (ch) => ch.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    const drawWords = () => {
      const typed = tyInput.value;
      const html = [];
      for (let i = 0; i < target.length; i += 1) {
        const ch = safeChar(target[i]);
        if (i < typed.length) {
          if (typed[i] === target[i]) html.push(`<span class="ok">${ch}</span>`);
          else html.push(`<span class="bad">${target[i] === " " ? "·" : ch}</span>`);
        } else if (i === typed.length) html.push(`<span class="now">${ch}</span>`);
        else html.push(`<span class="todo">${ch}</span>`);
      }
      for (let i = target.length; i < typed.length; i += 1) html.push(`<span class="bad">${safeChar(typed[i])}</span>`);
      tyWords.innerHTML = html.join("");
    };
    const numbers = (elapsed) => {
      const typed = tyInput.value;
      const { correct } = state(typed);
      const seconds = Math.max(0.001, elapsed);
      const wpm = typed ? Math.round((correct / 5) / (seconds / 60)) : 0;
      const acc = typed ? Math.round((100 * correct) / typed.length) : 100;
      if (tyWpm) tyWpm.textContent = String(wpm);
      if (tyAcc) tyAcc.textContent = `${acc}%`;
      if (tyLeft) tyLeft.textContent = running ? `${Math.max(0, duration - elapsed).toFixed(1)}s` : `${duration}s`;
      return { wpm, acc };
    };
    const finish = (elapsed) => {
      if (done) return;
      done = true;
      running = false;
      clearInterval(timer);
      timer = 0;
      const used = Math.min(Math.max(elapsed, 0.1), duration);
      const { wpm, acc } = numbers(used);
      if (tyLeft) tyLeft.textContent = "0.0s";
      tyInput.readOnly = true;
      tySaid.textContent = `Done in ${used.toFixed(1)} s: ${wpm} words per minute at ${acc}% accuracy. Press New words for another run.`;
    };
    const tick = () => {
      if (!running) return;
      const elapsed = (performance.now() - startedAt) / 1000;
      numbers(elapsed);
      if (elapsed >= duration) finish(elapsed);
    };
    const reset = () => {
      clearInterval(timer);
      timer = 0;
      running = false;
      done = false;
      startedAt = 0;
      duration = Number(tyTime ? tyTime.value : 30) || 30;
      const count = duration === 15 ? 22 : duration === 60 ? 62 : 36;
      target = makeText(count);
      tyInput.readOnly = false;
      tyInput.value = "";
      drawWords();
      numbers(0);
      tySaid.textContent = "Press Start, then type the words above. Backspace fixes mistakes.";
    };
    tyInput.addEventListener("input", () => {
      if (done) return;
      const typed = tyInput.value;
      if (!running && typed) {
        running = true;
        startedAt = performance.now();
        timer = setInterval(tick, 100);
      }
      const elapsed = running ? (performance.now() - startedAt) / 1000 : 0;
      drawWords();
      numbers(elapsed);
      if (typed.length >= target.length) finish(elapsed);
    });
    tyInput.addEventListener("paste", (event) => event.preventDefault());
    if (tyTime) tyTime.addEventListener("change", () => { reset(); tyInput.focus(); });
    if (tyStart) tyStart.addEventListener("click", () => tyInput.focus());
    if (tyRestart) tyRestart.addEventListener("click", () => { reset(); tyInput.focus(); });
    reset();
  }

  // ---- Cron lab
  const crInput = one("#cr-input");
  if (crInput) {
    const crDesc = one("#cr-desc"), crNext = one("#cr-next"), crSaid = one("#cr-said"), crPreset = one("#cr-preset"), crCopy = one("#cr-copy");
    const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
    const SHORT_DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const SHORT_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const FIELDS = ["minute", "hour", "day of month", "month", "day of week"];
    const RANGES = [[0, 59], [0, 23], [1, 31], [1, 12], [0, 7]];
    const ALIASES = {
      "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *", "@monthly": "0 0 1 * *", "@weekly": "0 0 * * 0",
      "@daily": "0 0 * * *", "@midnight": "0 0 * * *", "@hourly": "0 * * * *",
    };
    const pad2 = (value) => String(value).padStart(2, "0");
    const join = (parts) => parts.length <= 1 ? (parts[0] || "") : parts.length === 2 ? `${parts[0]} and ${parts[1]}` : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
    const head = (text) => text.charAt(0).toUpperCase() + text.slice(1);
    const ordinal = (value) => {
      const rest = value % 100;
      if (rest >= 10 && rest <= 20) return `${value}th`;
      return `${value}${({ 1: "st", 2: "nd", 3: "rd" })[value % 10] || "th"}`;
    };
    const runs = (values) => {
      const out = [];
      [...values].sort((a, b) => a - b).forEach((value) => {
        if (out.length && value === out[out.length - 1][1] + 1) out[out.length - 1][1] = value;
        else out.push([value, value]);
      });
      return out;
    };
    const atom = (token, index) => {
      const low = RANGES[index][0], high = RANGES[index][1];
      const clean = token.trim().toLowerCase();
      if (index === 3) {
        const month = MONTH_NAMES.findIndex((name) => name.toLowerCase() === clean || name.toLowerCase().slice(0, 3) === clean);
        if (month >= 0) return month + 1;
      }
      if (index === 4) {
        const day = WEEKDAYS.findIndex((name) => name.toLowerCase() === clean || name.toLowerCase().slice(0, 3) === clean);
        if (day >= 0) return day;
      }
      if (!/^\d+$/.test(clean)) throw new Error(`"${token}" is not a number for ${FIELDS[index]}.`);
      const value = Number(clean);
      if (value < low || value > high) throw new Error(`${value} is outside ${low} to ${high} for ${FIELDS[index]}.`);
      return value;
    };
    const field = (raw, index) => {
      const low = RANGES[index][0], high = RANGES[index][1];
      const norm = (values) => {
        const out = new Set(values);
        if (index === 4 && out.has(7)) { out.delete(7); out.add(0); }
        return out;
      };
      if (raw === "*" || raw === "?") {
        if (raw === "?" && index !== 2 && index !== 4) throw new Error("? is only for day of month and day of week.");
        const values = [];
        for (let value = low; value <= high; value += 1) values.push(value);
        return [norm(values), true];
      }
      const values = [];
      raw.split(",").forEach((part) => {
        const piece = part.trim();
        if (!piece) throw new Error(`The ${FIELDS[index]} field has an empty part.`);
        let base = piece, step = 1, hadStep = false;
        if (piece.includes("/")) {
          const at = piece.indexOf("/");
          base = piece.slice(0, at).trim();
          const stepText = piece.slice(at + 1);
          if (!/^\d+$/.test(stepText) || Number(stepText) <= 0) throw new Error(`The step in "${piece}" must be a number above 0.`);
          step = Number(stepText);
          hadStep = true;
          if (!base) throw new Error(`The step in "${piece}" needs a value before the slash.`);
        }
        let start, end;
        if (base === "*") { start = low; end = high; }
        else if (base.includes("-")) {
          const bits = base.split("-");
          if (bits.length > 2) throw new Error(`"${base}" has too many dashes.`);
          start = atom(bits[0], index); end = atom(bits[1], index);
        } else {
          start = atom(base, index); end = hadStep ? high : start;
        }
        if (start > end) throw new Error(`The range ${start}-${end} in ${FIELDS[index]} goes backwards.`);
        for (let value = start; value <= end; value += step) values.push(value);
      });
      return [norm(values), false];
    };
    const parseCron = (text0) => {
      let text = (text0 || "").trim();
      if (!text) throw new Error("Type a cron expression, like */5 * * * *.");
      const lower = text.toLowerCase();
      if (ALIASES[lower]) text = ALIASES[lower];
      else if (lower === "@reboot") throw new Error("@reboot runs when the computer starts, not at a time.");
      else if (lower.startsWith("@")) throw new Error(`Unknown shortcut ${text}. Try @hourly, @daily, @weekly, @monthly or @yearly.`);
      const parts = text.split(/\s+/);
      if (parts.length !== 5) throw new Error(`A cron schedule has 5 fields (minute, hour, day of month, month, day of week); this one has ${parts.length}.`);
      const keys = ["minute", "hour", "dom", "month", "dow"];
      const parsed = { expression: text };
      parts.forEach((part, index) => {
        try {
          const [values, star] = field(part, index);
          parsed[keys[index]] = values;
          parsed[keys[index] + "Star"] = star;
        } catch (error) {
          throw new Error(`${head(FIELDS[index])}: ${error.message}`);
        }
      });
      return parsed;
    };
    const named = (values, names, offset) => {
      const pieces = [];
      runs(values).forEach(([start, end]) => {
        if (end - start >= 2) pieces.push(`${names[start - offset]} to ${names[end - offset]}`);
        else for (let value = start; value <= end; value += 1) pieces.push(names[value - offset]);
      });
      return join(pieces);
    };
    const describeMonths = (values) => named(values, MONTH_NAMES, 1);
    const describeWeekdays = (values) => {
      const key = [...values].sort((a, b) => a - b).join(",");
      if (key === "1,2,3,4,5") return "weekdays";
      if (key === "0,6") return "weekends";
      return named(values, WEEKDAYS, 0);
    };
    const describeDays = (values) => {
      const pieces = [];
      runs(values).forEach(([start, end]) => {
        if (end - start >= 3) pieces.push(`${ordinal(start)} to ${ordinal(end)}`);
        else for (let value = start; value <= end; value += 1) pieces.push(ordinal(value));
      });
      return join(pieces);
    };
    const hoursText = (hours) => {
      const pieces = [];
      runs(new Set(hours)).forEach(([start, end]) => {
        if (end - start >= 2) pieces.push(`${pad2(start)}:00 to ${pad2(end)}:00`);
        else for (let value = start; value <= end; value += 1) pieces.push(`${pad2(value)}:00`);
      });
      return pieces.length > 6 ? `${hours.length} hours` : join(pieces);
    };
    const hoursWhen = (hours) => {
      const list = runs(new Set(hours));
      if (list.length === 1 && list[0][1] - list[0][0] >= 1) return `from ${pad2(list[0][0])}:00 to ${pad2(list[0][1])}:00`;
      return "during " + hoursText(hours);
    };
    const stepOf = (minutes) => {
      if (minutes.length < 2) return 0;
      const step = minutes[1] - minutes[0];
      if (step <= 0 || 60 % step !== 0) return 0;
      for (let i = 0; i < minutes.length; i += 1) if (minutes[i] !== i * step) return 0;
      return step;
    };
    const describe = (expression) => {
      const parsed = parseCron(expression);
      const minutes = [...parsed.minute].sort((a, b) => a - b);
      const hours = [...parsed.hour].sort((a, b) => a - b);
      const allMinutes = minutes.length === 60, allHours = hours.length === 24;
      let timeText;
      if (allMinutes) {
        timeText = allHours ? "Every minute" : "Every minute during " + hoursText(hours);
      } else if (minutes.length === 1) {
        const minute = minutes[0];
        if (allHours) timeText = minute === 0 ? "Every hour, on the hour" : `Every hour at minute ${minute}`;
        else if (hours.length === 1) timeText = `At ${pad2(hours[0])}:${pad2(minute)}`;
        else if (minute === 0 && hours.length >= 2 && runs(new Set(hours)).length === 1) timeText = `Every hour from ${pad2(hours[0])}:00 to ${pad2(hours[hours.length - 1])}:00`;
        else if (hours.length <= 8) timeText = "At " + join(hours.map((hour) => `${pad2(hour)}:${pad2(minute)}`));
        else timeText = `At minute ${minute} past ${hoursText(hours)}`;
      } else {
        const step = stepOf(minutes);
        if (step) timeText = allHours ? `Every ${step} minutes` : `Every ${step} minutes, ${hoursWhen(hours)}`;
        else if (minutes.length * hours.length <= 8) {
          const times = [];
          hours.forEach((hour) => minutes.forEach((minute) => times.push(`${pad2(hour)}:${pad2(minute)}`)));
          timeText = "At " + join(times);
        } else if (allHours) timeText = "At minutes " + join(minutes.map(String)) + " past every hour";
        else timeText = "At minutes " + join(minutes.map(String)) + " past " + hoursText(hours);
      }
      let dateText;
      if (!parsed.domStar && !parsed.dowStar) dateText = `on the ${describeDays(parsed.dom)} of the month or on ${describeWeekdays(parsed.dow)}`;
      else if (!parsed.domStar) dateText = `on the ${describeDays(parsed.dom)} of the month`;
      else if (!parsed.dowStar) dateText = "on " + describeWeekdays(parsed.dow);
      else dateText = "";
      const monthText = parsed.monthStar ? "" : "in " + describeMonths(parsed.month);
      return [timeText, dateText, monthText].filter(Boolean).join(" ");
    };
    const dayMatches = (parsed, day) => {
      const dom = parsed.dom.has(day.getDate());
      const dow = parsed.dow.has(day.getDay());
      if (parsed.domStar && parsed.dowStar) return true;
      if (!parsed.domStar && !parsed.dowStar) return dom || dow;
      return !parsed.domStar ? dom : dow;
    };
    const nextRuns = (expression, from, count) => {
      const parsed = parseCron(expression);
      const start = new Date(from.getTime());
      start.setSeconds(0, 0);
      start.setMinutes(start.getMinutes() + 1);
      const hours = [...parsed.hour].sort((a, b) => a - b);
      const minutes = [...parsed.minute].sort((a, b) => a - b);
      const found = [];
      const day = new Date(start.getFullYear(), start.getMonth(), start.getDate());
      const limit = new Date(day.getTime());
      limit.setDate(limit.getDate() + 366 * 12);
      while (day <= limit && found.length < count) {
        if (parsed.month.has(day.getMonth() + 1) && dayMatches(parsed, day)) {
          for (const hour of hours) {
            for (const minute of minutes) {
              const moment = new Date(day.getFullYear(), day.getMonth(), day.getDate(), hour, minute);
              if (moment < start) continue;
              found.push(moment);
              if (found.length >= count) break;
            }
            if (found.length >= count) break;
          }
        }
        day.setDate(day.getDate() + 1);
      }
      return found;
    };
    const whenText = (moment, now) => {
      const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
      const day = new Date(moment.getFullYear(), moment.getMonth(), moment.getDate());
      const days = Math.round((day - today) / 86400000);
      const clock = `${pad2(moment.getHours())}:${pad2(moment.getMinutes())}`;
      if (days === 0) return `Today, ${clock}`;
      if (days === 1) return `Tomorrow, ${clock}`;
      if (days > 1 && days < 7) return `${WEEKDAYS[moment.getDay()]}, ${clock}`;
      return `${SHORT_DAYS[moment.getDay()]} ${pad2(moment.getDate())} ${SHORT_MONTHS[moment.getMonth()]} ${moment.getFullYear()}, ${clock}`;
    };
    const draw = () => {
      const expression = crInput.value;
      try {
        const now = new Date();
        const text = describe(expression);
        const list = nextRuns(expression, now, 5);
        crDesc.textContent = text;
        crDesc.classList.remove("bad");
        crNext.textContent = list.length ? list.map((moment) => whenText(moment, now)).join("\n") : "No run in the next 12 years.";
        crNext.classList.remove("bad");
        crSaid.classList.remove("bad");
        crSaid.textContent = list.length ? "The next five runs are listed above. Nothing leaves this tab." : "This schedule never runs on a real calendar date.";
      } catch (error) {
        crDesc.textContent = "Check the schedule";
        crNext.textContent = "";
        crSaid.classList.add("bad");
        crSaid.textContent = error.message;
      }
    };
    crInput.addEventListener("input", draw);
    if (crPreset) crPreset.addEventListener("change", () => {
      if (!crPreset.value) return;
      crInput.value = crPreset.value;
      crPreset.value = "";
      draw();
    });
    if (crCopy) crCopy.addEventListener("click", async () => {
      if (!crNext.textContent || crNext.classList.contains("bad")) { crSaid.textContent = "There are no runs to copy yet."; return; }
      crSaid.textContent = (await copy(crNext.textContent)) ? "Copied the next run times." : "Could not copy. Select the times and copy them by hand.";
    });
    draw();
  }

  // ---- Subnet lab
  const snInput = one("#sn-input");
  if (snInput) {
    const snPreset = one("#sn-preset"), snPrefix = one("#sn-prefix"), snHead = one("#sn-head"), snDetails = one("#sn-details"), snParts = one("#sn-parts"), snSaid = one("#sn-said"), snCopy = one("#sn-copy");
    const toInt = (parts) => ((parts[0] * 256 + parts[1]) * 256 + parts[2]) * 256 + parts[3];
    const toIp = (value) => `${Math.floor(value / 16777216) % 256}.${Math.floor(value / 65536) % 256}.${Math.floor(value / 256) % 256}.${value % 256}`;
    const parseIp = (text) => {
      const parts = text.split(".");
      if (parts.length !== 4 || parts.some((part) => !/^\d{1,3}$/.test(part) || Number(part) > 255)) throw new Error(`"${text}" is not an IPv4 address.`);
      return parts.map(Number);
    };
    const parseNetwork = (text0) => {
      let raw = (text0 || "").trim().replace(/\s+/g, " ");
      if (!raw) throw new Error("Type an IPv4 address like 192.168.1.10/24.");
      if (raw.includes(" ")) {
        const pieces = raw.split(" ");
        if (pieces.length !== 2) throw new Error("Use one address with /prefix, like 192.168.1.10/24, or an address and a netmask.");
        const mask = pieces[1];
        let prefix;
        if (/^\d{1,2}$/.test(mask)) prefix = Number(mask);
        else {
          const bits = parseIp(mask);
          const value = toInt(bits);
          let seenZero = false, count = 0;
          for (let bit = 31; bit >= 0; bit -= 1) {
            const on = Math.floor(value / (2 ** bit)) % 2 === 1;
            if (on) {
              if (seenZero) throw new Error(`"${mask}" is not a subnet mask (try 255.255.255.0 or /24).`);
              count += 1;
            } else seenZero = true;
          }
          prefix = count;
        }
        raw = `${pieces[0]}/${prefix}`;
      }
      if (!raw.includes("/")) raw += "/32";
      const slash = raw.indexOf("/");
      if (slash !== raw.lastIndexOf("/")) throw new Error(`"${raw}" is not an IPv4 address with a prefix (try 192.168.1.10/24).`);
      const ipText = raw.slice(0, slash), prefixText = raw.slice(slash + 1);
      const octets = parseIp(ipText);
      if (!/^\d+$/.test(prefixText) || Number(prefixText) > 32) throw new Error(`"${raw}" has a prefix that is not between /0 and /32.`);
      const prefix = Number(prefixText);
      const ipInt = toInt(octets);
      const size = 2 ** (32 - prefix);
      const network = Math.floor(ipInt / size) * size;
      const broadcast = network + size - 1;
      let first, last, usable;
      if (prefix === 32) { first = network; last = network; usable = 1; }
      else if (prefix === 31) { first = network; last = broadcast; usable = 2; }
      else { first = network + 1; last = broadcast - 1; usable = Math.max(0, size - 2); }
      const firstOctet = octets[0];
      let kind;
      if (firstOctet === 127) kind = "Loopback";
      else if (firstOctet === 169 && octets[1] === 254) kind = "Link-local";
      else if (firstOctet >= 224 && firstOctet < 240) kind = "Multicast";
      else if (firstOctet === 0 || firstOctet >= 240) kind = "Reserved";
      else if (firstOctet === 10 || (firstOctet === 172 && octets[1] >= 16 && octets[1] <= 31) || (firstOctet === 192 && octets[1] === 168)) kind = "Private";
      else kind = "Public";
      const cls = firstOctet < 128 ? "A" : firstOctet < 192 ? "B" : firstOctet < 224 ? "C" : firstOctet < 240 ? "D (multicast)" : "E (reserved)";
      return {
        ip: toIp(ipInt), cidr: `${toIp(network)}/${prefix}`, prefix, size, networkInt: network,
        broadcast: toIp(broadcast), first: toIp(first), last: toIp(last), usable, class: cls, kind,
        ipInt, hex: ipInt.toString(16).toUpperCase().padStart(8, "0"),
      };
    };
    const splitNetwork = (info, wanted, limit) => {
      if (wanted < info.prefix || wanted > 32) throw new Error(`Choose a prefix between /${info.prefix} and /32 for splitting ${info.cidr}.`);
      const total = 2 ** (wanted - info.prefix);
      const count = Math.min(total, limit);
      const subSize = 2 ** (32 - wanted);
      const list = [];
      for (let index = 0; index < count; index += 1) {
        const start = info.networkInt + index * subSize;
        const end = start + subSize - 1;
        const usable = wanted === 32 ? 1 : wanted === 31 ? 2 : Math.max(0, subSize - 2);
        const first = wanted === 32 || wanted === 31 ? start : start + 1;
        const last = wanted === 32 ? start : wanted === 31 ? end : end - 1;
        list.push({ cidr: `${toIp(start)}/${wanted}`, first: toIp(first), last: toIp(last), usable, prefix: wanted });
      }
      return { total, newPrefix: wanted, truncated: total > count, subnets: list };
    };
    const subnetsText = (result, most) => {
      const lines = result.subnets.slice(0, most).map((part) => {
        const hosts = part.prefix === 32 ? "one address" : part.prefix === 31 ? "2 point-to-point addresses" : `${part.usable.toLocaleString("en-US")} hosts`;
        return `${part.cidr.padEnd(19)} ${part.first} - ${part.last}   ${hosts}`;
      });
      const shown = Math.min(most, result.subnets.length);
      if (result.total > shown) lines.push(`... and ${(result.total - shown).toLocaleString("en-US")} more subnets in all.`);
      return lines.join("\n");
    };
    let desiredPrefix = 26;
    let current = null;
    const drawSplit = () => {
      if (!current) { snParts.textContent = ""; return; }
      const wanted = Number(snPrefix.value.replace("/", ""));
      if (!Number.isFinite(wanted)) return;
      try {
        const result = splitNetwork(current, wanted, 64);
        snParts.classList.remove("bad");
        snSaid.classList.remove("bad");
        snParts.textContent = subnetsText(result, 24);
        snSaid.textContent = `${result.total.toLocaleString("en-US")} subnet${result.total === 1 ? "" : "s"} of /${wanted}${result.truncated ? " (first 64 shown)" : ""}. Nothing leaves this tab.`;
      } catch (error) {
        current = null;
        snParts.textContent = "";
        snSaid.classList.add("bad");
        snSaid.textContent = error.message;
      }
    };
    const draw = () => {
      try {
        const info = parseNetwork(snInput.value);
        current = info;
        snSaid.classList.remove("bad");
        snHead.classList.remove("bad");
        snHead.textContent = `${info.cidr} - ${info.usable.toLocaleString("en-US")} usable host${info.usable === 1 ? "" : "s"}`;
        const netmask = toIp(4294967296 - info.size), wildcard = toIp(info.size - 1);
        const rows = [
          ["Address", info.ip], ["Network", info.cidr], ["Netmask", netmask], ["Wildcard", wildcard],
          ["Broadcast", info.broadcast], ["First host", info.first], ["Last host", info.last],
          ["Usable hosts", info.usable.toLocaleString("en-US")], ["All addresses", info.size.toLocaleString("en-US")],
          ["Class", info.class], ["Type", info.kind], ["As a number", info.ipInt.toLocaleString("en-US")], ["As hex", info.hex],
        ];
        snDetails.textContent = rows.map(([name, value]) => name.padEnd(15) + value).join("\n");
        const choices = [];
        for (let prefix = info.prefix + 1; prefix <= 32; prefix += 1) choices.push(`/${prefix}`);
        snPrefix.innerHTML = "";
        if (!choices.length) {
          const option = document.createElement("option");
          option.textContent = "/32";
          snPrefix.appendChild(option);
          snPrefix.disabled = true;
          snParts.textContent = "";
          snSaid.textContent = "A /32 is one address, so it cannot be split into smaller networks.";
          snSaid.classList.remove("bad");
          return;
        }
        snPrefix.disabled = false;
        choices.forEach((label) => {
          const option = document.createElement("option");
          option.textContent = label;
          snPrefix.appendChild(option);
        });
        const wanted = choices.includes(`/${desiredPrefix}`) ? `/${desiredPrefix}` : choices.includes("/26") ? "/26" : choices[0];
        snPrefix.value = wanted;
        desiredPrefix = Number(wanted.slice(1));
        drawSplit();
      } catch (error) {
        current = null;
        snHead.textContent = "Check the address";
        snDetails.textContent = "";
        snParts.textContent = "";
        snSaid.classList.add("bad");
        snSaid.textContent = error.message;
      }
    };
    snInput.addEventListener("input", draw);
    snPrefix.addEventListener("change", () => {
      desiredPrefix = Number(snPrefix.value.replace("/", "")) || desiredPrefix;
      drawSplit();
    });
    if (snPreset) snPreset.addEventListener("change", () => {
      if (!snPreset.value) return;
      snInput.value = snPreset.value;
      snPreset.value = "";
      draw();
    });
    if (snCopy) snCopy.addEventListener("click", async () => {
      if (!snDetails.textContent) { snSaid.textContent = "There is no network to copy yet."; return; }
      snSaid.textContent = (await copy(snDetails.textContent)) ? "Copied the network details." : "Could not copy. Select the details and copy them by hand.";
    });
    draw();
  }

  // ---- Readability lab
  {
    const rdText = one("#rd-text");
    if (rdText) {
      const rdLevel = one("#rd-level"), rdReport = one("#rd-report"), rdCopy = one("#rd-copy"), rdSample = one("#rd-sample"), rdSaid = one("#rd-said");
      const RD_WORD = /[\p{L}\p{N}]+(?:['\u2019-][\p{L}\p{N}]+)*/gu;
      const RD_SAMPLE = "Small tools should be quick, private and easy to understand. When a sentence is short and the words are familiar, most people read it without stopping.\n\nLonger sentences with several clauses, unusual vocabulary and numbers can make a page harder to read, especially when someone is tired or in a hurry. A good editor cuts what is not needed and keeps the point clear.";
      const rdFormatTime = (seconds) => {
        if (seconds < 60) return `${seconds} sec`;
        const minutes = Math.floor(seconds / 60), rest = seconds % 60;
        return `${minutes} min ${String(rest).padStart(2, "0")} sec`;
      };
      const rdSyllables = (word) => {
        let clean = String(word).toLowerCase().replace(/[^a-z]/g, "");
        if (!clean) return 0;
        if (clean.length <= 3) return 1;
        clean = clean.replace(/(?:[^laeiouy]es|ed|[^laeiouy]e)$/, "").replace(/^y/, "");
        const groups = clean.match(/[aeiouy]+/g) || [];
        return Math.max(1, groups.length);
      };
      const rdLevelOf = (flesch) => {
        if (flesch >= 90) return "Very easy";
        if (flesch >= 80) return "Easy";
        if (flesch >= 70) return "Fairly easy";
        if (flesch >= 60) return "Plain English";
        if (flesch >= 50) return "Fairly difficult";
        if (flesch >= 30) return "Difficult";
        return "Very difficult";
      };
      const rdParagraphs = (text) => String(text).trim().split(/\n\s*\n/).map((part) => part.trim()).filter(Boolean);
      const rdSentences = (text) => String(text).split(/[.!?]+(?:\s+|$)/).map((part) => part.trim()).filter(Boolean);
      let rdCurrent = null;
      const rdAnalyze = (raw) => {
        const text = String(raw || "");
        const list = text.match(RD_WORD) || [];
        const words = list.length;
        const chars = text.length;
        const charsNoSpaces = Array.from(text).filter((ch) => !/\s/.test(ch)).length;
        if (!words) {
          return { chars, charsNoSpaces, words: 0, unique: 0, sentences: 0, paragraphs: 0, syllables: 0, letters: 0, avgWordsSentence: 0, avgSyllablesWord: 0, avgWordLength: 0, readingSec: 0, speakingSec: 0, flesch: null, fkGrade: null, fog: null, smog: null, cli: null, ari: null, level: "", topWords: [], longest: [] };
        }
        const sentences = Math.max(1, rdSentences(text).length);
        const paragraphs = Math.max(1, rdParagraphs(text).length);
        let syllableTotal = 0, letters = 0, alnum = 0, complexWords = 0;
        for (const word of list) {
          const count = rdSyllables(word);
          syllableTotal += count;
          if (count >= 3) complexWords += 1;
        }
        for (const ch of text) {
          if (/\p{L}/u.test(ch)) letters += 1;
          if (/[\p{L}\p{N}]/u.test(ch)) alnum += 1;
        }
        const wps = words / sentences, spw = syllableTotal / words;
        const flesch = Math.max(0, Math.min(100, 206.835 - 1.015 * wps - 84.6 * spw));
        const fkGrade = Math.max(0, 0.39 * wps + 11.8 * spw - 15.59);
        const fog = Math.max(0, 0.4 * (wps + 100 * complexWords / words));
        const smog = Math.max(0, 1.043 * Math.sqrt(complexWords * (30 / sentences)) + 3.1291);
        const cli = Math.max(0, 0.0588 * (letters / words * 100) - 0.296 * (sentences / words * 100) - 15.8);
        const ari = Math.max(0, 4.71 * (alnum / words) + 0.5 * wps - 21.43);
        const counts = new Map();
        for (const word of list) {
          const key = word.toLowerCase().replace(/^['-]+|['-]+$/g, "");
          if (key) counts.set(key, (counts.get(key) || 0) + 1);
        }
        const topWords = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 8);
        const longest = [...new Set(list.filter((word) => word.length >= 4))].sort((a, b) => b.length - a.length || a.toLowerCase().localeCompare(b.toLowerCase())).slice(0, 8);
        return {
          chars, charsNoSpaces, words, unique: counts.size, sentences, paragraphs,
          syllables: syllableTotal, letters,
          avgWordsSentence: Math.round(wps * 10) / 10,
          avgSyllablesWord: Math.round(spw * 100) / 100,
          avgWordLength: Math.round((list.reduce((sum, word) => sum + word.length, 0) / words) * 10) / 10,
          readingSec: Math.max(1, Math.round(words * 0.3)),
          speakingSec: Math.max(1, Math.round(words * 60 / 130)),
          flesch: Math.round(flesch * 10) / 10, fkGrade: Math.round(fkGrade * 10) / 10,
          fog: Math.round(fog * 10) / 10, smog: Math.round(smog * 10) / 10,
          cli: Math.round(cli * 10) / 10, ari: Math.round(ari * 10) / 10,
          level: rdLevelOf(flesch), topWords, longest
        };
      };
      const rdReportText = (info) => {
        if (!info.words) return "Type or paste some text and the counts, readability scores and word lists appear here.";
        const num = (value) => value.toLocaleString("en-US");
        const lines = [
          `Words          ${num(info.words)} (${num(info.unique)} different)`,
          `Characters     ${num(info.chars)} (${num(info.charsNoSpaces)} without spaces)`,
          `Sentences      ${num(info.sentences)}`,
          `Paragraphs     ${num(info.paragraphs)}`,
          `Reading time   ${rdFormatTime(info.readingSec)}`,
          `Speaking time  ${rdFormatTime(info.speakingSec)}`,
          "",
          "Readability",
          `Flesch reading ease   ${info.flesch.toFixed(1)}  (${info.level})`,
          `Flesch-Kincaid grade  ${info.fkGrade.toFixed(1)}`,
          `Gunning fog           ${info.fog.toFixed(1)}`,
          `SMOG                  ${info.smog.toFixed(1)}`,
          `Coleman-Liau          ${info.cli.toFixed(1)}`,
          `Automated readability ${info.ari.toFixed(1)}`,
          "",
          `Average sentence  ${info.avgWordsSentence.toFixed(1)} words`,
          `Average word      ${info.avgWordLength.toFixed(1)} characters, ${info.avgSyllablesWord.toFixed(2)} syllables`
        ];
        if (info.topWords.length) lines.push("", "Most used words", "  " + info.topWords.map(([word, count]) => `${word} (${count})`).join(", "));
        if (info.longest.length) lines.push("", "Longest words", "  " + info.longest.join(", "));
        return lines.join("\n");
      };
      const rdDraw = () => {
        const info = rdAnalyze(rdText.value);
        rdCurrent = info;
        if (!info.words) {
          rdLevel.textContent = "Type or paste some text to see how it reads.";
          rdLevel.classList.remove("bad");
          rdReport.textContent = rdReportText(info);
          rdSaid.textContent = "Nothing leaves this tab.";
          rdSaid.classList.remove("bad");
          return;
        }
        rdLevel.classList.remove("bad");
        rdLevel.textContent = `${info.level} - grade ${info.fkGrade.toFixed(1)}`;
        rdReport.textContent = rdReportText(info);
        rdSaid.classList.remove("bad");
        rdSaid.textContent = `${info.words.toLocaleString("en-US")} words - about ${rdFormatTime(info.readingSec)} to read - nothing leaves this tab.`;
      };
      rdText.addEventListener("input", rdDraw);
      if (rdCopy) rdCopy.addEventListener("click", async () => {
        if (!rdCurrent || !rdCurrent.words) { rdSaid.textContent = "There is nothing to copy yet."; rdSaid.classList.add("bad"); return; }
        const ok = await copy(rdReportText(rdCurrent));
        rdSaid.textContent = ok ? "Copied the readability report." : "Could not copy. Select the report and copy it by hand.";
        rdSaid.classList.toggle("bad", !ok);
      });
      if (rdSample) rdSample.addEventListener("click", () => {
        rdText.value = RD_SAMPLE;
        rdDraw();
        rdSaid.textContent = "Filled the page with a sample text.";
        rdText.focus();
      });
      rdDraw();
    }
  }

  // ---- Contrast lab
  {
    const ctPreview = one("#ct-preview");
    if (ctPreview) {
      const ctFg = one("#ct-fg"), ctBg = one("#ct-bg"), ctFgHex = one("#ct-fg-hex"), ctBgHex = one("#ct-bg-hex");
      const ctRatio = one("#ct-ratio"), ctSaid = one("#ct-said"), ctSwap = one("#ct-swap"), ctFix = one("#ct-fix"), ctCopy = one("#ct-copy"), ctPreset = one("#ct-preset");
      const ctAa = one("#ct-aa"), ctAaa = one("#ct-aaa"), ctAaLarge = one("#ct-aa-large"), ctAaaLarge = one("#ct-aaa-large");
      const ctNormalize = (text) => {
        const raw = String(text || "").trim();
        const match = raw.match(/^#?([0-9a-f]{3}|[0-9a-f]{6})$/i);
        if (!match) throw new Error(`"${raw}" is not a hex color. Try #2eb4ff.`);
        let digits = match[1].toLowerCase();
        if (digits.length === 3) digits = digits.split("").map((ch) => ch + ch).join("");
        return "#" + digits;
      };
      const ctHexToRgb = (color) => {
        const clean = ctNormalize(color);
        return [parseInt(clean.slice(1, 3), 16), parseInt(clean.slice(3, 5), 16), parseInt(clean.slice(5, 7), 16)];
      };
      const ctRgbToHex = (rgb) => "#" + rgb.map((value) => Math.max(0, Math.min(255, Math.round(value)))).map((value) => value.toString(16).padStart(2, "0")).join("");
      const ctChannel = (value) => {
        const c = value / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      };
      const ctLuminance = (color) => {
        const [r, g, b] = ctHexToRgb(color);
        return 0.2126 * ctChannel(r) + 0.7152 * ctChannel(g) + 0.0722 * ctChannel(b);
      };
      const ctRatioOf = (fg, bg) => {
        const first = ctLuminance(fg), second = ctLuminance(bg);
        return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
      };
      const ctLevelOf = (ratio) => ratio >= 7 ? "AAA" : ratio >= 4.5 ? "AA" : ratio >= 3 ? "AA large" : "Fail";
      const ctClosestPass = (foreground, background, target = 4.5) => {
        const start = ctHexToRgb(foreground), bg = ctNormalize(background), fg = ctNormalize(foreground);
        if (ctRatioOf(fg, bg) >= target) return fg;
        let best = null;
        for (const goal of [[255, 255, 255], [0, 0, 0]]) {
          for (let step = 1; step <= 100; step += 1) {
            const amount = step / 100;
            const candidate = ctRgbToHex(start.map((value, index) => Math.round(value + (goal[index] - value) * amount)));
            if (ctRatioOf(candidate, bg) >= target) {
              if (best === null || step < best.step) best = { step, color: candidate };
              break;
            }
          }
        }
        if (best) return best.color;
        return ctRatioOf("#ffffff", bg) >= ctRatioOf("#000000", bg) ? "#ffffff" : "#000000";
      };
      let ctCurrent = null;
      const ctDraw = () => {
        let fg, bg;
        try {
          fg = ctNormalize(ctFgHex.value);
          bg = ctNormalize(ctBgHex.value);
        } catch (error) {
          ctCurrent = null;
          ctRatio.textContent = "Check the colors";
          ctRatio.classList.add("bad");
          ctPreview.style.background = "var(--card)";
          ctPreview.style.color = "var(--soft)";
          ctPreview.style.borderColor = "var(--line)";
          for (const value of [ctAa, ctAaa, ctAaLarge, ctAaaLarge]) { value.textContent = "--"; value.className = ""; }
          ctSaid.textContent = error.message;
          ctSaid.classList.add("bad");
          return;
        }
        ctFg.value = fg;
        ctBg.value = bg;
        const ratio = ctRatioOf(fg, bg);
        const info = { fg, bg, ratio, aa: ratio >= 4.5, aaa: ratio >= 7, aa_large: ratio >= 3, aaa_large: ratio >= 4.5, level: ctLevelOf(ratio) };
        ctCurrent = info;
        ctRatio.classList.remove("bad");
        ctRatio.textContent = `${ratio.toFixed(2)} : 1 - ${info.level}`;
        ctPreview.style.background = info.bg;
        ctPreview.style.color = info.fg;
        ctPreview.style.borderColor = info.fg;
        const setCheck = (element, ok) => { element.textContent = ok ? "Pass" : "Fail"; element.className = ok ? "ok" : "no"; };
        setCheck(ctAa, info.aa);
        setCheck(ctAaa, info.aaa);
        setCheck(ctAaLarge, info.aa_large);
        setCheck(ctAaaLarge, info.aaa_large);
        ctSaid.classList.remove("bad");
        ctSaid.textContent = `Text ${info.fg} on ${info.bg}. Aim for 4.5:1 for normal text and 3:1 for large text.`;
      };
      ctFg.addEventListener("input", () => { ctFgHex.value = ctFg.value; ctDraw(); });
      ctBg.addEventListener("input", () => { ctBgHex.value = ctBg.value; ctDraw(); });
      ctFgHex.addEventListener("input", ctDraw);
      ctBgHex.addEventListener("input", ctDraw);
      if (ctSwap) ctSwap.addEventListener("click", () => {
        const fg = ctFgHex.value, bg = ctBgHex.value;
        ctFgHex.value = bg;
        ctBgHex.value = fg;
        ctDraw();
      });
      if (ctFix) ctFix.addEventListener("click", () => {
        if (!ctCurrent) { ctSaid.textContent = "Fix the colors first."; ctSaid.classList.add("bad"); return; }
        if (ctCurrent.aa) { ctSaid.classList.remove("bad"); ctSaid.textContent = "This pair already passes AA for normal text."; return; }
        const fixed = ctClosestPass(ctCurrent.fg, ctCurrent.bg, 4.5);
        ctFgHex.value = fixed;
        ctDraw();
        ctSaid.textContent = `Adjusted the text color to ${fixed} so it passes AA.`;
      });
      if (ctCopy) ctCopy.addEventListener("click", async () => {
        if (!ctCurrent) { ctSaid.textContent = "Fix the colors first."; ctSaid.classList.add("bad"); return; }
        const css = `/* Contrast ${ctCurrent.ratio.toFixed(2)} : 1 (${ctCurrent.level}) */\ncolor: ${ctCurrent.fg};\nbackground-color: ${ctCurrent.bg};\n`;
        const ok = await copy(css);
        ctSaid.textContent = ok ? "Copied the CSS." : "Could not copy. Select the colors and copy them by hand.";
        ctSaid.classList.toggle("bad", !ok);
      });
      if (ctPreset) ctPreset.addEventListener("change", () => {
        if (!ctPreset.value) return;
        const [fg, bg] = ctPreset.value.split("|");
        ctFgHex.value = "#" + fg;
        ctBgHex.value = "#" + bg;
        ctPreset.value = "";
        ctDraw();
      });
      ctDraw();
    }
  }

  // ---- Compare texts
  {
    const dfLeft = one("#df-left");
    if (dfLeft) {
      const dfRight = one("#df-right"), dfOut = one("#df-out"), dfSummary = one("#df-summary"), dfSaid = one("#df-said"), dfSwap = one("#df-swap"), dfCopy = one("#df-copy"), dfSample = one("#df-sample");
      const DF_LEFT = "Small tools should be quick and private.\nEverything stays on your PC.\nThis line will be replaced.\nA line that goes away.\nThe last line stays the same.";
      const DF_RIGHT = "Small tools should be quick, private and easy to understand.\nEverything stays on your PC.\nThis line has been changed.\nA new line takes its place.\nThe last line stays the same.";
      const dfSplit = (text) => {
        if (!text) return [];
        const parts = String(text).replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
        if (parts.length && parts[parts.length - 1] === "") parts.pop();
        return parts;
      };
      const dfCompare = (leftText, rightText) => {
        const a = dfSplit(leftText), b = dfSplit(rightText);
        const m = a.length, n = b.length;
        const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
        for (let i = 1; i <= m; i += 1) {
          for (let j = 1; j <= n; j += 1) {
            dp[i][j] = a[i - 1] === b[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);
          }
        }
        const ops = [];
        let i = m, j = n;
        while (i > 0 || j > 0) {
          if (i > 0 && j > 0 && a[i - 1] === b[j - 1]) { ops.unshift({ kind: "same", text: a[i - 1] }); i -= 1; j -= 1; }
          else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) { ops.unshift({ kind: "add", text: b[j - 1] }); j -= 1; }
          else { ops.unshift({ kind: "del", text: a[i - 1] }); i -= 1; }
        }
        let added = 0, removed = 0, same = 0, blocks = 0, inBlock = false;
        for (const op of ops) {
          if (op.kind === "same") { same += 1; inBlock = false; }
          else {
            if (op.kind === "add") added += 1; else removed += 1;
            if (!inBlock) { blocks += 1; inBlock = true; }
          }
        }
        const identical = added === 0 && removed === 0;
        return { a: a.length, b: b.length, ops, added, removed, same, blocks, identical };
      };
      const dfText = (info) => info.ops.map((op) => (op.kind === "same" ? "  " : op.kind === "add" ? "+ " : "- ") + op.text).join("\n");
      const dfSummaryText = (info) => {
        if (!info.a && !info.b) return "Both sides are empty.";
        if (info.identical) return `No differences - both sides have ${info.a} line${info.a === 1 ? "" : "s"}.`;
        const bits = [];
        if (info.added) bits.push(`${info.added} added`);
        if (info.removed) bits.push(`${info.removed} removed`);
        return `${bits.join(", ")} - ${info.blocks} changed block${info.blocks === 1 ? "" : "s"}, ${info.same} unchanged line${info.same === 1 ? "" : "s"}.`;
      };
      let dfCurrent = null;
      const dfDraw = () => {
        const info = dfCompare(dfLeft.value, dfRight.value);
        dfCurrent = info;
        dfSummary.textContent = dfSummaryText(info);
        dfSummary.style.color = "";
        dfOut.classList.remove("bad");
        if (info.identical) {
          dfSummary.style.color = "#8fe3b0";
          dfOut.textContent = info.a ? "The two sides are the same." : "Paste text on both sides to see what changed.";
        } else {
          dfOut.textContent = dfText(info);
        }
        dfSaid.classList.remove("bad");
        dfSaid.textContent = `${info.a} line${info.a === 1 ? "" : "s"} on the left, ${info.b} on the right - nothing leaves this tab.`;
      };
      dfLeft.addEventListener("input", dfDraw);
      dfRight.addEventListener("input", dfDraw);
      if (dfSwap) dfSwap.addEventListener("click", () => {
        const left = dfLeft.value;
        dfLeft.value = dfRight.value;
        dfRight.value = left;
        dfDraw();
      });
      if (dfSample) dfSample.addEventListener("click", () => {
        dfLeft.value = DF_LEFT;
        dfRight.value = DF_RIGHT;
        dfDraw();
        dfSaid.textContent = "Loaded the sample pair - nothing leaves this tab.";
      });
      if (dfCopy) dfCopy.addEventListener("click", async () => {
        if (!dfCurrent || dfCurrent.identical || (!dfCurrent.a && !dfCurrent.b)) {
          dfSaid.textContent = "There is no difference to copy.";
          dfSaid.classList.add("bad");
          return;
        }
        const ok = await copy(dfText(dfCurrent));
        dfSaid.textContent = ok ? "Copied the diff." : "Could not copy. Select the diff and copy it by hand.";
        dfSaid.classList.toggle("bad", !ok);
      });
      dfDraw();
    }
  }

  // ---- Passwords
  {
    const pwKind = one("#pw-kind");
    if (pwKind) {
      const pwSize = one("#pw-size"), pwOut = one("#pw-out"), pwBits = one("#pw-bits"), pwSaid = one("#pw-said"), pwMake = one("#pw-make"), pwCopy = one("#pw-copy");
      const pwChars = one(".pw-chars"), pwWords = one(".pw-words");
      const boxes = { upper: one("#pw-upper"), lower: one("#pw-lower"), digits: one("#pw-digits"), symbols: one("#pw-symbols"), caps: one("#pw-caps"), number: one("#pw-number") };
      const PW_UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
      const PW_LOWER = "abcdefghijklmnopqrstuvwxyz";
      const PW_DIGITS = "0123456789";
      const PW_SYMBOLS = "!@#$%^&*-_=+?.,:;()[]{}";
      const PW_WORDS = ["amber", "anchor", "apple", "apricot", "arrow", "atlas", "badge", "bamboo", "beacon", "berry", "bison", "blanket", "breeze", "bridge", "cactus", "camera", "candle", "canvas", "cedar", "cinder", "clover", "cobalt", "comet", "coral", "cosmos", "crane", "crater", "daisy", "delta", "desert", "dolphin", "eagle", "ember", "engine", "falcon", "fern", "fjord", "flame", "flute", "forest", "fossil", "fox", "galaxy", "garden", "geyser", "ginger", "glacier", "granite", "harbor", "hazel", "island", "ivory", "jasper", "jungle", "kettle", "lantern", "laser", "lemon", "lily", "lunar", "maple", "marble", "meadow", "meteor", "mint", "mirror", "monsoon", "moss", "nebula", "nectar", "oasis", "ocean", "olive", "onyx", "orbit", "otter", "panda", "pebble", "pepper", "pine", "planet", "plume", "pony", "prism", "puffin", "quartz", "quill", "rain", "raven", "reef", "ridge", "river", "robin", "rocket", "saffron", "sage", "sails", "salmon", "satin", "shadow", "shell", "silver", "sky", "slate", "snow", "solar", "sparrow", "spruce", "star", "stone", "storm", "summit", "sunset", "swift", "tiger", "timber", "topaz", "trail", "tulip", "tundra", "turtle", "valley", "velvet", "violet", "walnut", "water", "whale", "willow", "window", "winter", "wolf", "zephyr"];
      const PW_LENGTHS = [12, 16, 20, 24, 32, 48];
      const PW_COUNTS = [4, 5, 6, 7, 8];
      const pwRand = (n) => {
        if (window.crypto && window.crypto.getRandomValues) {
          const limit = Math.floor(4294967296 / n) * n;
          const buf = new Uint32Array(1);
          let value = 0;
          do { window.crypto.getRandomValues(buf); value = buf[0]; } while (value >= limit);
          return value % n;
        }
        return Math.floor(Math.random() * n);
      };
      const pwShuffle = (list) => {
        for (let i = list.length - 1; i > 0; i -= 1) {
          const j = pwRand(i + 1);
          const temp = list[i]; list[i] = list[j]; list[j] = temp;
        }
        return list;
      };
      const pwStrength = (bits) => (bits < 35 ? "Weak" : bits < 50 ? "Fair" : bits < 65 ? "Good" : bits < 85 ? "Strong" : "Excellent");
      const pwFill = () => {
        const passphrase = pwKind.value === "passphrase";
        const choices = passphrase ? PW_COUNTS : PW_LENGTHS;
        pwSize.innerHTML = "";
        for (const value of choices) {
          const option = document.createElement("option");
          option.value = String(value);
          option.textContent = `${value} ${passphrase ? "words" : "characters"}`;
          pwSize.append(option);
        }
        pwSize.value = String(passphrase ? 5 : 20);
        if (pwChars) pwChars.hidden = passphrase;
        if (pwWords) pwWords.hidden = !passphrase;
      };
      let pwCurrent = "";
      const pwShow = (bits, detail) => {
        pwOut.textContent = pwCurrent;
        const strength = pwStrength(bits);
        pwBits.textContent = `${bits.toFixed(1)} bits - ${strength}`;
        pwBits.style.color = (strength === "Excellent" || strength === "Strong") ? "#8fe3b0" : strength === "Good" ? "#ffb020" : "#ff8da1";
        pwOut.classList.remove("bad");
        pwBits.classList.remove("bad");
        pwSaid.classList.remove("bad");
        pwSaid.textContent = `${detail}. Made in this tab and never saved. Nothing leaves this page.`;
      };
      const pwMakeOne = () => {
        const passphrase = pwKind.value === "passphrase";
        pwOut.classList.remove("bad");
        pwBits.classList.remove("bad");
        pwSaid.classList.remove("bad");
        if (passphrase) {
          const count = Number(pwSize.value) || 5;
          const picked = [];
          for (let i = 0; i < count; i += 1) {
            let word = PW_WORDS[pwRand(PW_WORDS.length)];
            if (boxes.caps && boxes.caps.checked) word = word.charAt(0).toUpperCase() + word.slice(1);
            picked.push(word);
          }
          const withNumber = Boolean(boxes.number && boxes.number.checked);
          if (withNumber) picked.push(String(10 + pwRand(90)));
          pwCurrent = picked.join("-");
          const bits = Math.round((count * Math.log2(PW_WORDS.length) + (withNumber ? Math.log2(90) : 0)) * 10) / 10;
          pwShow(bits, `${count} words${withNumber ? " and a number" : ""}`);
        } else {
          const groups = [];
          if (boxes.upper && boxes.upper.checked) groups.push(PW_UPPER);
          if (boxes.lower && boxes.lower.checked) groups.push(PW_LOWER);
          if (boxes.digits && boxes.digits.checked) groups.push(PW_DIGITS);
          if (boxes.symbols && boxes.symbols.checked) groups.push(PW_SYMBOLS);
          if (!groups.length) {
            pwCurrent = "";
            pwOut.textContent = "Pick at least one character set.";
            pwOut.classList.add("bad");
            pwBits.textContent = "0 bits";
            pwBits.classList.add("bad");
            pwSaid.textContent = "Pick at least one character set.";
            pwSaid.classList.add("bad");
            return;
          }
          const pool = groups.join("");
          const length = Number(pwSize.value) || 20;
          const chars = [];
          for (const group of groups) { if (chars.length < length) chars.push(group[pwRand(group.length)]); }
          while (chars.length < length) chars.push(pool[pwRand(pool.length)]);
          pwShuffle(chars);
          pwCurrent = chars.join("");
          const bits = Math.round(length * Math.log2(pool.length) * 10) / 10;
          pwShow(bits, `${length} characters from ${pool.length} possible`);
        }
      };
      pwKind.addEventListener("change", () => { pwFill(); pwMakeOne(); });
      pwSize.addEventListener("change", pwMakeOne);
      Object.values(boxes).forEach((box) => { if (box) box.addEventListener("change", pwMakeOne); });
      if (pwMake) pwMake.addEventListener("click", () => {
        pwMakeOne();
        if (pwCurrent) {
          pwSaid.classList.remove("bad");
          pwSaid.textContent = "Made a new password. Made in this tab and never saved.";
        }
      });
      if (pwCopy) pwCopy.addEventListener("click", async () => {
        if (!pwCurrent) {
          pwSaid.textContent = "Make a password first.";
          pwSaid.classList.add("bad");
          return;
        }
        const ok = await copy(pwCurrent);
        pwSaid.textContent = ok ? "Copied the password. It is not saved." : "Could not copy. Select it and copy it by hand.";
        pwSaid.classList.toggle("bad", !ok);
      });
      pwFill();
      pwMakeOne();
    }
  }

  // ---- Morse lab
  {
    const moIn = one("#mo-in");
    if (moIn) {
      const moMode = one("#mo-mode"), moOut = one("#mo-out"), moNote = one("#mo-note"), moSaid = one("#mo-said"), moCopy = one("#mo-copy"), moSample = one("#mo-sample");
      const moInLabel = one("#mo-in-label"), moOutLabel = one("#mo-out-label");
      const MO_MORSE = { A: ".-", B: "-...", C: "-.-.", D: "-..", E: ".", F: "..-.", G: "--.", H: "....", I: "..", J: ".---", K: "-.-", L: ".-..", M: "--", N: "-.", O: "---", P: ".--.", Q: "--.-", R: ".-.", S: "...", T: "-", U: "..-", V: "...-", W: ".--", X: "-..-", Y: "-.--", Z: "--..", "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "!": "-.-.--", "'": ".----.", '"': ".-..-.", ":": "---...", ";": "-.-.-.", "/": "-..-.", "(": "-.--.", ")": "-.--.-", "&": ".-...", "-": "-....-", "+": ".-.-.", "=": "-...-", "@": ".--.-." };
      const MO_REVERSE = {};
      Object.entries(MO_MORSE).forEach(([letter, code]) => { MO_REVERSE[code] = letter; });
      const MO_SAMPLE = "Hello world. This is Morse code at 15 words a minute.";
      const moEncode = (text) => {
        const words = [];
        for (const word of String(text).toUpperCase().split(/\s+/)) {
          if (!word) continue;
          const letters = [];
          for (const ch of word) {
            if (MO_MORSE[ch]) letters.push(MO_MORSE[ch]);
            else if (ch === "\n") continue;
            else letters.push("?");
          }
          if (letters.length) words.push(letters.join(" "));
        }
        return words.join(" / ");
      };
      const moDecode = (morse) => {
        const clean = String(morse).replace(/[•·]/g, ".").replace(/[–—−_]/g, "-").replace(/\|/g, "/");
        const words = [];
        for (const part of clean.split("/")) {
          const letters = [];
          for (const token of part.trim().split(/\s+/)) {
            if (!token) continue;
            letters.push(MO_REVERSE[token] || "?");
          }
          if (letters.length) words.push(letters.join(""));
        }
        return words.join(" ");
      };
      const moUnits = (morse) => {
        const words = String(morse).split("/").map((part) => part.trim());
        let total = 0;
        for (let wi = 0; wi < words.length; wi += 1) {
          const letters = words[wi].split(/\s+/).filter(Boolean);
          if (!letters.length) continue;
          if (wi > 0 && total) total += 7;
          letters.forEach((code, li) => {
            if (li > 0) total += 3;
            [...code].forEach((mark, si) => {
              if (si > 0) total += 1;
              total += mark === "." ? 1 : 3;
            });
          });
        }
        return total;
      };
      const moSeconds = (morse, wpm = 15) => (wpm <= 0 ? 0 : Math.round(moUnits(morse) * (1.2 / wpm) * 10) / 10);
      let moCurrent = "";
      const moSetLabels = () => {
        const encoding = moMode.value === "encode";
        if (moInLabel) moInLabel.textContent = encoding ? "Your text" : "Morse code";
        if (moOutLabel) moOutLabel.textContent = encoding ? "Morse code" : "Plain text";
      };
      const moDraw = () => {
        const encoding = moMode.value === "encode";
        const input = moIn.value;
        moNote.classList.remove("bad");
        moOut.classList.remove("bad");
        if (!input.trim()) {
          moCurrent = "";
          moOut.textContent = "";
          moNote.textContent = encoding ? "Type something to turn it into Morse code." : "Paste dots and dashes to read them.";
          moSaid.textContent = "Nothing leaves this tab.";
          return;
        }
        const result = encoding ? moEncode(input) : moDecode(input);
        moCurrent = result;
        moOut.textContent = result;
        if (!result) {
          moNote.textContent = encoding ? "No letters, numbers or punctuation to encode." : "No Morse code letters found.";
          moNote.classList.add("bad");
        } else if (encoding) {
          const marks = result.split(/\s+/).filter((token) => token && token !== "/").length;
          moNote.textContent = `${marks} mark${marks === 1 ? "" : "s"} - about ${moSeconds(result).toFixed(1)} seconds at 15 words a minute.`;
        } else {
          const words = result.split(/\s+/).filter(Boolean).length;
          moNote.textContent = `${words} word${words === 1 ? "" : "s"} decoded from ${moUnits(result)} units.`;
        }
        moSaid.classList.remove("bad");
        moSaid.textContent = "Nothing leaves this tab. The desktop app opens and drops files too.";
      };
      moIn.addEventListener("input", moDraw);
      moMode.addEventListener("change", () => {
        const encoding = moMode.value === "encode";
        const oldSample = encoding ? moEncode(MO_SAMPLE) : MO_SAMPLE;
        const newSample = encoding ? MO_SAMPLE : moEncode(MO_SAMPLE);
        if (!moIn.value.trim() || moIn.value === oldSample) moIn.value = newSample;
        moSetLabels();
        moDraw();
      });
      if (moSample) moSample.addEventListener("click", () => {
        moIn.value = moMode.value === "encode" ? MO_SAMPLE : moEncode(MO_SAMPLE);
        moSetLabels();
        moDraw();
        moSaid.textContent = "Loaded the sample message.";
      });
      if (moCopy) moCopy.addEventListener("click", async () => {
        if (!moCurrent) { moSaid.textContent = "There is no result to copy yet."; moSaid.classList.add("bad"); return; }
        const ok = await copy(moCurrent);
        moSaid.textContent = ok ? "Copied the result." : "Could not copy. Select the result and copy it by hand.";
        moSaid.classList.toggle("bad", !ok);
      });
      moSetLabels();
      moDraw();
    }
  }

  // ---- Cipher lab
  {
    const ciIn = one("#ci-in");
    if (ciIn) {
      const ciMode = one("#ci-mode"), ciDirection = one("#ci-direction"), ciShift = one("#ci-shift"), ciKey = one("#ci-key"), ciOut = one("#ci-out"), ciNote = one("#ci-note"), ciSaid = one("#ci-said"), ciCopy = one("#ci-copy"), ciSample = one("#ci-sample");
      const CI_SAMPLE = "Meet me by the old bridge at seven. Bring the map and a warm coat.";
      const ciShiftLetter = (code, shift) => {
        if (code >= 65 && code <= 90) return String.fromCharCode(((code - 65 + shift) % 26 + 26) % 26 + 65);
        if (code >= 97 && code <= 122) return String.fromCharCode(((code - 97 + shift) % 26 + 26) % 26 + 97);
        return String.fromCharCode(code);
      };
      const ciCaesar = (text, shift, decode) => {
        const amount = (decode ? -shift : shift) % 26;
        return [...String(text)].map((ch) => ciShiftLetter(ch.charCodeAt(0), amount)).join("");
      };
      const ciAtbash = (text) => [...String(text)].map((ch) => {
        const code = ch.charCodeAt(0);
        if (code >= 65 && code <= 90) return String.fromCharCode(90 - (code - 65));
        if (code >= 97 && code <= 122) return String.fromCharCode(122 - (code - 97));
        return ch;
      }).join("");
      const ciVigenere = (text, key, decode) => {
        const values = [];
        for (const ch of String(key).toUpperCase()) {
          const code = ch.charCodeAt(0);
          if (code >= 65 && code <= 90) values.push(code - 65);
        }
        if (!values.length) throw new Error("Type a key with letters for Vigenere, like LEMON.");
        let index = 0;
        return [...String(text)].map((ch) => {
          const code = ch.charCodeAt(0);
          if ((code >= 65 && code <= 90) || (code >= 97 && code <= 122)) {
            const shift = values[index % values.length];
            index += 1;
            return ciShiftLetter(code, decode ? -shift : shift);
          }
          return ch;
        }).join("");
      };
      const ciConvert = (text, mode, shift, key, decode) => {
        let result;
        if (mode === "caesar") result = ciCaesar(text, Number(shift) || 3, decode);
        else if (mode === "rot13") result = ciCaesar(text, 13, false);
        else if (mode === "atbash") result = ciAtbash(text);
        else if (mode === "vigenere") result = ciVigenere(text, key, decode);
        else throw new Error("Pick Caesar, ROT13, Atbash or Vigenere.");
        const changed = [...result].filter((ch) => /[A-Za-z]/.test(ch)).length;
        return { result, changed };
      };
      const ciShowFields = () => {
        const mode = ciMode.value;
        const caesar = mode === "caesar";
        const vigenere = mode === "vigenere";
        ciShift.hidden = !caesar;
        ciKey.hidden = !vigenere;
        ciDirection.disabled = !(caesar || vigenere);
      };
      let ciCurrent = "";
      const ciDraw = () => {
        ciShowFields();
        ciNote.classList.remove("bad");
        ciOut.classList.remove("bad");
        const text = ciIn.value;
        if (!text.trim()) {
          ciCurrent = "";
          ciOut.textContent = "";
          ciNote.textContent = "Type something to encode or decode.";
          ciSaid.textContent = "Nothing leaves this tab.";
          return;
        }
        const mode = ciMode.value;
        const decode = ciDirection.value === "decode";
        const labels = { caesar: "Caesar", rot13: "ROT13", atbash: "Atbash", vigenere: "Vigenere" };
        const action = (mode === "rot13" || mode === "atbash") ? mode.toUpperCase() : `${labels[mode]} ${decode ? "decode" : "encode"}`;
        try {
          const info = ciConvert(text, mode, Number(ciShift.value) || 3, ciKey.value, decode);
          ciCurrent = info.result;
          ciOut.textContent = info.result;
          ciNote.textContent = `${action} - ${info.changed} letter${info.changed === 1 ? "" : "s"} in the result.`;
          ciSaid.classList.remove("bad");
          ciSaid.textContent = "Nothing leaves this tab. The desktop app remembers your cipher, shift, key and text.";
        } catch (error) {
          ciCurrent = "";
          ciOut.textContent = "";
          ciNote.textContent = error.message;
          ciNote.classList.add("bad");
        }
      };
      ciIn.addEventListener("input", ciDraw);
      ciMode.addEventListener("change", ciDraw);
      ciDirection.addEventListener("change", ciDraw);
      ciShift.addEventListener("change", ciDraw);
      ciKey.addEventListener("input", ciDraw);
      if (ciSample) ciSample.addEventListener("click", () => {
        ciIn.value = CI_SAMPLE;
        ciDraw();
        ciSaid.textContent = "Loaded the sample message.";
      });
      if (ciCopy) ciCopy.addEventListener("click", async () => {
        if (!ciCurrent) { ciSaid.textContent = "Fix any message above first."; ciSaid.classList.add("bad"); return; }
        const ok = await copy(ciCurrent);
        ciSaid.textContent = ok ? "Copied the result." : "Could not copy. Select the result and copy it by hand.";
        ciSaid.classList.toggle("bad", !ok);
      });
      ciDraw();
    }
  }

  // ---- Number lab
  const nbEntry = one("#nb-entry");
  if (nbEntry) {
    const nbBase = one("#nb-base"), nbOther = one("#nb-other"), nbOp = one("#nb-op"), nbOut = one("#nb-out"), nbBits = one("#nb-bits"), nbText = one("#nb-text"), nbCodes = one("#nb-codes"), nbSaid = one("#nb-said");
    const digits = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    const MASK = 0xFFFFFFFFn, SIGN = 0x80000000n, FULL = 0x100000000n;
    const parseBig = (text, base) => {
      let raw = String(text || "").trim().replace(/[_\s]/g, "");
      if (!raw) throw new Error("Type a number to convert.");
      let sign = 1n;
      if (raw[0] === "+" || raw[0] === "-") { if (raw[0] === "-") sign = -1n; raw = raw.slice(1); }
      if (!raw || raw[0] === "+" || raw[0] === "-") throw new Error("Type digits after the sign.");
      const prefix = { 2: "0b", 8: "0o", 16: "0x" }[base];
      if (prefix && raw.toLowerCase().startsWith(prefix)) raw = raw.slice(2);
      if (base === 16 && raw.length > 1 && raw.toLowerCase().endsWith("h")) raw = raw.slice(0, -1);
      if (!raw) throw new Error(`Type digits for a base-${base} number.`);
      let value = 0n;
      for (const ch of raw.toUpperCase()) {
        const digit = digits.indexOf(ch);
        if (digit < 0 || digit >= base) throw new Error(`"${String(text).trim()}" is not a valid base-${base} number.`);
        value = value * BigInt(base) + BigInt(digit);
      }
      return sign * value;
    };
    const formatBig = (value, base) => {
      let left = BigInt(value);
      if (left === 0n) return "0";
      let sign = "";
      if (left < 0n) { sign = "-"; left = -left; }
      const step = BigInt(base);
      let out = "";
      while (left > 0n) { out = digits[Number(left % step)] + out; left /= step; }
      return sign + out;
    };
    const unsigned32 = (value) => { const masked = BigInt(value) & MASK; return masked < 0n ? masked + FULL : masked; };
    const signed32 = (value) => { const u = unsigned32(value); return u >= SIGN ? u - FULL : u; };
    const bitwiseBig = (a, b, op) => {
      const left = unsigned32(a);
      if (op === "Shift left" || op === "Shift right") {
        const count = Number(b);
        if (!Number.isInteger(count) || count < 0 || count > 31) throw new Error("Use a shift count from 0 to 31.");
        return op === "Shift left" ? unsigned32(left << BigInt(count)) : left >> BigInt(count);
      }
      const right = unsigned32(b);
      if (op === "AND") return left & right;
      if (op === "OR") return left | right;
      if (op === "XOR") return left ^ right;
      throw new Error("Pick AND, OR, XOR, Shift left or Shift right.");
    };
    const safeChar = (ch) => ch === "\n" ? "\\n" : ch === "\r" ? "\\r" : ch === "\t" ? "\\t" : ch === " " ? "space" : (/\p{C}/u.test(ch) ? `U+${ch.codePointAt(0).toString(16).toUpperCase().padStart(4, "0")}` : ch);
    const codesReport = (text) => {
      if (!text) return "";
      const chars = [...text].slice(0, 200);
      const lines = ["Char   Code     Dec     UTF-8            HTML", "-".repeat(52)];
      for (const ch of chars) {
        const cp = ch.codePointAt(0);
        const bytes = [...new TextEncoder().encode(ch)].map((b) => b.toString(16).toUpperCase().padStart(2, "0")).join(" ");
        const shown = safeChar(ch).padEnd(6);
        lines.push(`${shown} ${("U+" + cp.toString(16).toUpperCase().padStart(4, "0")).padEnd(8)} ${String(cp).padStart(7)}  ${bytes.padEnd(16)} &#x${cp.toString(16).toUpperCase()};`);
      }
      if ([...text].length > 200) lines.push(`... and ${[...text].length - 200} more characters (showing the first 200).`);
      return lines.join("\n");
    };
    let nbCurrent = "";
    let nbCodeText = "";
    const draw = () => {
      const base = Number(nbBase.value);
      nbOut.classList.remove("bad"); nbBits.classList.remove("bad"); nbSaid.classList.remove("bad");
      nbCodeText = codesReport(nbText.value);
      nbCodes.textContent = nbCodeText;
      if (!nbEntry.value.trim()) {
        nbOut.textContent = ""; nbBits.textContent = ""; nbCurrent = ""; nbSaid.textContent = "Type a number to convert. Nothing leaves this tab.";
        return;
      }
      try {
        const value = parseBig(nbEntry.value, base);
        const u = unsigned32(value), s = signed32(value);
        const used = value >= -0x80000000n && value <= MASK ? u : (value < 0n ? -value : value);
        const bits = Math.max(1, used.toString(2).length);
        const ones = used.toString(2).split("").filter((c) => c === "1").length;
        const bytes = Math.max(1, Math.ceil(bits / 8));
        nbCurrent = [
          `Binary    ${formatBig(value, 2)}`,
          `Octal     ${formatBig(value, 8)}`,
          `Decimal   ${formatBig(value, 10)}`,
          `Hex       ${formatBig(value, 16)}`,
          "",
          `32-bit unsigned  ${u}`,
          `32-bit signed    ${s}`,
          `Bits set         ${ones} of ${bits}  ·  ${bytes} byte${bytes === 1 ? "" : "s"}`,
        ].join("\n");
        nbOut.textContent = nbCurrent;
        const otherRaw = nbOther.value.trim();
        if (!otherRaw) { nbBits.textContent = "Type a second number"; }
        else {
          const result = bitwiseBig(value, parseBig(otherRaw, base), nbOp.value);
          const signed = signed32(result);
          nbBits.textContent = `${result}  (0x${result.toString(16).toUpperCase()})${signed !== result ? `  signed ${signed}` : ""}`;
        }
        nbSaid.textContent = `Base ${base}: ${formatBig(value, 10)} in decimal. Nothing leaves this tab.`;
      } catch (error) {
        nbCurrent = ""; nbOut.textContent = ""; nbBits.textContent = "";
        nbOut.classList.add("bad");
        nbSaid.classList.add("bad");
        nbSaid.textContent = error.message;
      }
    };
    nbEntry.addEventListener("input", draw);
    nbOther.addEventListener("input", draw);
    nbBase.addEventListener("change", draw);
    nbOp.addEventListener("change", draw);
    nbText.addEventListener("input", draw);
    one("#nb-sample").addEventListener("click", () => {
      nbEntry.value = "172"; nbBase.value = "10"; nbOther.value = "12"; nbOp.value = "AND"; nbText.value = "Hi \u03bb \u{1F30C}";
      draw(); nbSaid.textContent = "Filled in a sample number and text.";
    });
    one("#nb-use").addEventListener("click", () => {
      try {
        const value = parseBig(nbEntry.value, Number(nbBase.value));
        const other = parseBig(nbOther.value, Number(nbBase.value));
        const result = bitwiseBig(value, other, nbOp.value);
        nbBase.value = "10"; nbEntry.value = result.toString(); draw();
      } catch (error) { nbSaid.classList.add("bad"); nbSaid.textContent = error.message; }
    });
    one("#nb-copy").addEventListener("click", async () => {
      if (!nbCurrent) { nbSaid.textContent = "There is nothing to copy yet."; nbSaid.classList.add("bad"); return; }
      const ok = await copy(nbCurrent);
      nbSaid.classList.toggle("bad", !ok);
      nbSaid.textContent = ok ? "Copied the number results." : "Could not copy. Select the results and copy them by hand.";
    });
    one("#nb-copy-codes").addEventListener("click", async () => {
      if (!nbCodeText) { nbSaid.textContent = "There are no character codes to copy yet."; nbSaid.classList.add("bad"); return; }
      const ok = await copy(nbCodeText);
      nbSaid.classList.toggle("bad", !ok);
      nbSaid.textContent = ok ? "Copied the character codes." : "Could not copy. Select the codes and copy them by hand.";
    });
    draw();
  }

  // ---- Palette lab
  const plHex = one("#pl-hex");
  if (plHex) {
    const plColor = one("#pl-color"), plScheme = one("#pl-scheme"), plPreview = one("#pl-preview"), plSwatches = one("#pl-swatches"), plTints = one("#pl-tints"), plCss = one("#pl-css"), plSaid = one("#pl-said");
    const HEX = /^[0-9a-f]+$/;
    const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
    const normHex = (text) => {
      let raw = String(text || "").trim().toLowerCase();
      if (raw.startsWith("#")) raw = raw.slice(1);
      if (raw.length === 3 && HEX.test(raw)) raw = [...raw].map((c) => c + c).join("");
      if (raw.length !== 6 || !HEX.test(raw)) throw new Error("Type a hex color like #2eb4ff or #2bf.");
      return `#${raw}`;
    };
    const hexRgb = (color) => { const text = normHex(color); return [parseInt(text.slice(1, 3), 16), parseInt(text.slice(3, 5), 16), parseInt(text.slice(5, 7), 16)]; };
    const rgbHex = (rgb) => `#${rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")}`;
    const rgbHsl = (rgb) => {
      const [r, g, b] = rgb.map((v) => v / 255);
      const hi = Math.max(r, g, b), lo = Math.min(r, g, b), l = (hi + lo) / 2, d = hi - lo;
      if (d === 0) return [0, 0, l];
      const denom = 1 - Math.abs(2 * l - 1), s = denom === 0 ? 0 : d / denom;
      let h = hi === r ? ((g - b) / d) % 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4;
      return [((h * 60) % 360 + 360) % 360, s, l];
    };
    const hslRgb = (h, s, l) => {
      h = (((h % 360) + 360) % 360) / 360; s = clamp(s); l = clamp(l);
      if (s === 0) { const v = Math.round(l * 255); return [v, v, v]; }
      const q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
      const part = (t) => {
        t = ((t % 1) + 1) % 1;
        if (t < 1 / 6) return p + (q - p) * 6 * t;
        if (t < 1 / 2) return q;
        if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
        return p;
      };
      return [part(h + 1 / 3), part(h), part(h - 1 / 3)].map((v) => Math.round(v * 255));
    };
    const fromHsl = (h, s, l) => rgbHex(hslRgb(h, s, l));
    const mix = (a, b, amount) => {
      const x = hexRgb(a), y = hexRgb(b), t = clamp(amount);
      return rgbHex(x.map((v, i) => v + (y[i] - v) * t));
    };
    const lum = (color) => {
      const parts = hexRgb(color).map((v) => v / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
      return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2];
    };
    const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const textOn = (color) => (ratio(color, "#ffffff") >= ratio(color, "#07102a") ? "#ffffff" : "#07102a");
    const SCHEME_NAMES = ["Complementary", "Analogous", "Triadic", "Tetradic", "Split complementary", "Monochromatic"];
    const scheme = (color, kind) => {
      const base = normHex(color);
      const wanted = String(kind || "").trim().toLowerCase();
      const found = SCHEME_NAMES.find((name) => name.toLowerCase() === wanted);
      if (!found) throw new Error("Pick a color scheme.");
      const [h, s, l] = rgbHsl(hexRgb(base));
      const turn = (deg, dl = 0, ds = 0) => fromHsl((h + deg + 360) % 360, clamp(s + ds), clamp(l + dl, 0.04, 0.96));
      if (found === "Complementary") {
        const opposite = turn(180);
        return [base, opposite, mix(base, "#ffffff", 0.25), mix(opposite, "#ffffff", 0.25), mix(base, "#000000", 0.25)];
      }
      if (found === "Analogous") return [-30, -15, 0, 15, 30].map((d) => turn(d));
      if (found === "Triadic") return [0, 120, 240].map((d) => turn(d));
      if (found === "Tetradic") return [0, 90, 180, 270].map((d) => turn(d));
      if (found === "Split complementary") return [0, 150, 210].map((d) => turn(d));
      return [-0.30, -0.15, 0, 0.15, 0.30].map((d) => fromHsl(h, s, clamp(l + d, 0.04, 0.96)));
    };
    const shadesOf = (color) => {
      const base = normHex(color);
      return [...[0.8, 0.6, 0.4, 0.2].map((k) => mix(base, "#000000", k)), base, ...[0.2, 0.4, 0.6, 0.8].map((k) => mix(base, "#ffffff", k))];
    };
    const cssFor = (colors, name) => {
      const lines = [`/* ${name} */`, ":root {"];
      colors.slice(0, 8).forEach((c, i) => lines.push(`  --palette-${i + 1}: ${c};`));
      ["--a", "--b", "--c"].forEach((v, i) => { if (i < colors.length) lines.push(`  ${v}: ${colors[i]};`); });
      lines.push("}");
      colors.slice(0, 8).forEach((c, i) => lines.push(`.on-palette-${i + 1} { color: ${textOn(c)}; }`));
      return lines.join("\n");
    };
    let plColors = [], plCurrent = "", plCssText = "";
    const swatchButton = (color, small = false) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = small ? "pl-swatch small" : "pl-swatch";
      button.textContent = color.toUpperCase();
      button.title = `Click to copy ${color.toUpperCase()}`;
      button.style.backgroundColor = color;
      button.style.color = textOn(color);
      button.addEventListener("click", async () => {
        const ok = await copy(color.toUpperCase());
        plSaid.classList.toggle("bad", !ok);
        plSaid.textContent = ok ? `Copied ${color.toUpperCase()}.` : `Select and copy ${color.toUpperCase()} by hand.`;
      });
      return button;
    };
    const draw = () => {
      plSaid.classList.remove("bad");
      plSwatches.replaceChildren(); plTints.replaceChildren();
      let base;
      try { base = normHex(plHex.value); } catch (error) {
        plColors = []; plCurrent = ""; plCssText = ""; plCss.textContent = "";
        plPreview.removeAttribute("style"); plPreview.style.background = "var(--card)"; plPreview.style.color = "var(--text)";
        plSaid.classList.add("bad"); plSaid.textContent = error.message; return;
      }
      plPreview.style.background = base;
      plPreview.style.color = textOn(base);
      let colors;
      try { colors = scheme(base, plScheme.value); } catch (error) { plSaid.classList.add("bad"); plSaid.textContent = error.message; return; }
      plColors = colors; plCurrent = base;
      colors.forEach((color) => plSwatches.append(swatchButton(color)));
      shadesOf(base).forEach((color) => plTints.append(swatchButton(color, true)));
      plCssText = cssFor(colors, `${plScheme.value} from ${base.toUpperCase()}`);
      plCss.textContent = plCssText;
      plSaid.textContent = `${plScheme.value} · ${colors.length} colors. Base contrast on #04060f is ${ratio(base, "#04060f").toFixed(2)}:1. Click a swatch to copy it.`;
    };
    const syncColor = (color) => {
      plHex.value = color; plColor.value = color; draw();
    };
    plHex.addEventListener("input", () => {
      try { const c = normHex(plHex.value); plColor.value = c; } catch { /* keep the picker */ }
      draw();
    });
    plColor.addEventListener("input", () => syncColor(plColor.value));
    plScheme.addEventListener("change", draw);
    one("#pl-random").addEventListener("click", () => {
      const color = `#${Math.floor(Math.random() * 0x1000000).toString(16).padStart(6, "0")}`;
      syncColor(color); plSaid.textContent = `New base color ${color.toUpperCase()}.`;
    });
    one("#pl-copy").addEventListener("click", async () => {
      if (!plColors.length) { plSaid.textContent = "Fix the base color first."; plSaid.classList.add("bad"); return; }
      const text = [`${plScheme.value} from ${plCurrent.toUpperCase()}`, ...plColors.map((c) => `${c.toUpperCase()}  contrast on #04060f ${ratio(c, "#04060f").toFixed(2)}:1`)].join("\n");
      const ok = await copy(text);
      plSaid.classList.toggle("bad", !ok);
      plSaid.textContent = ok ? `Copied ${plColors.length} colors.` : "Could not copy. Select the colors and copy them by hand.";
    });
    one("#pl-copy-css").addEventListener("click", async () => {
      if (!plCssText) { plSaid.textContent = "Fix the base color first."; plSaid.classList.add("bad"); return; }
      const ok = await copy(plCssText);
      plSaid.classList.toggle("bad", !ok);
      plSaid.textContent = ok ? "Copied the CSS variables." : "Could not copy. Select the CSS and copy it by hand.";
    });
    draw();
  }

  // ---- Date lab
  const dtStart = one("#dt-start");
  if (dtStart) {
    const dtEnd = one("#dt-end"), dtAmount = one("#dt-amount"), dtUnit = one("#dt-unit"), dtOut = one("#dt-out"), dtSaid = one("#dt-said");
    const WDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
    const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const DAY = 86400000;
    const utcDate = (y, m0, day) => { const d = new Date(0); d.setUTCHours(0, 0, 0, 0); d.setUTCFullYear(y, m0, day); return d; };
    const parseIso = (text) => {
      const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(text || ""));
      if (!m) throw new Error("Pick a start and an end date.");
      const y = Number(m[1]), mo = Number(m[2]), da = Number(m[3]);
      const d = utcDate(y, mo - 1, da);
      if (d.getUTCFullYear() !== y || d.getUTCMonth() !== mo - 1 || d.getUTCDate() !== da) throw new Error("Pick a real date.");
      return d;
    };
    const isoOf = (d) => `${String(d.getUTCFullYear()).padStart(4, "0")}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
    const longOf = (d) => `${WDAYS[(d.getUTCDay() + 6) % 7]}, ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
    const monthDays = (y, m0) => utcDate(y, m0 + 1, 0).getUTCDate();
    const addMonthsDate = (d, months) => {
      const total = d.getUTCFullYear() * 12 + d.getUTCMonth() + months;
      const y = Math.floor(total / 12), m0 = ((total % 12) + 12) % 12;
      return utcDate(y, m0, Math.min(d.getUTCDate(), monthDays(y, m0)));
    };
    const addBusiness = (d, n) => {
      let cur = d, left = Math.abs(n);
      const dir = n < 0 ? -1 : 1;
      while (left > 0) {
        cur = new Date(cur.getTime() + dir * DAY);
        const wd = (cur.getUTCDay() + 6) % 7;
        if (wd < 5) left -= 1;
      }
      return cur;
    };
    const addUnit = (d, n, unit) => {
      if (unit === "days") return new Date(d.getTime() + n * DAY);
      if (unit === "weeks") return new Date(d.getTime() + n * 7 * DAY);
      if (unit === "months") return addMonthsDate(d, n);
      return addBusiness(d, n);
    };
    const weekdaysBetween = (a, b) => {
      if (a.getTime() === b.getTime()) return 0;
      const dir = b > a ? 1 : -1;
      const s = dir > 0 ? a : b, e = dir > 0 ? b : a;
      const total = Math.round((e - s) / DAY);
      const weeks = Math.floor(total / 7), extra = total % 7;
      let count = weeks * 5;
      for (let i = 1; i <= extra; i += 1) {
        const wd = new Date(s.getTime() + (weeks * 7 + i) * DAY).getUTCDay();
        if (wd !== 0 && wd !== 6) count += 1;
      }
      return count * dir;
    };
    const isoWeek = (d) => {
      const t = utcDate(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
      const day = t.getUTCDay() || 7;
      t.setUTCDate(t.getUTCDate() + 4 - day);
      const start = utcDate(t.getUTCFullYear(), 0, 1);
      return { week: Math.ceil((Math.round((t - start) / DAY) + 1) / 7), year: t.getUTCFullYear() };
    };
    const facts = (d) => {
      const y = d.getUTCFullYear();
      const leap = (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
      const doy = Math.round((d - utcDate(y, 0, 1)) / DAY) + 1;
      const iw = isoWeek(d);
      const unix = Math.floor(d.getTime() / 1000);
      return {
        long: longOf(d), iso: isoOf(d), week: iw.week, weekYear: iw.year,
        quarter: Math.floor(d.getUTCMonth() / 3) + 1,
        doy, yearDays: leap ? 366 : 365, leap,
        monthDays: monthDays(y, d.getUTCMonth()),
        unixStart: unix, unixEnd: unix + 86399
      };
    };
    const factsLines = (name, f) => [
      `${name.padEnd(6)} ${f.long}  (${f.iso})`,
      `  ISO week ${String(f.week).padStart(2, "0")} of ${f.weekYear}, quarter ${f.quarter}, day ${f.doy} of ${f.yearDays}`,
      `  ${f.leap ? "Leap year" : "Common year"}, ${f.monthDays} days this month, ${f.yearDays - f.doy} days left in the year`,
      `  Unix: ${f.unixStart} at 00:00 UTC to ${f.unixEnd} at 23:59:59 UTC`
    ];
    let dtMoved = null, dtReport = "";
    const draw = () => {
      dtSaid.classList.remove("bad");
      let a, b;
      try { a = parseIso(dtStart.value); b = parseIso(dtEnd.value); } catch (error) {
        dtReport = ""; dtMoved = null; dtOut.textContent = `Check the dates: ${error.message}`;
        dtSaid.classList.add("bad"); dtSaid.textContent = error.message; return;
      }
      const raw = String(dtAmount.value || "").trim();
      const amount = Number(raw);
      if (!raw || !Number.isInteger(amount) || Math.abs(amount) > 100000) {
        dtReport = ""; dtMoved = null; dtOut.textContent = "Check the amount: type a whole number under 100,000, like 30 or -7.";
        dtSaid.classList.add("bad"); dtSaid.textContent = "The amount must be a whole number under 100,000."; return;
      }
      const unit = dtUnit.value;
      const moved = addUnit(a, amount, unit);
      if (Math.abs(moved.getUTCFullYear()) > 9999) {
        dtReport = ""; dtMoved = null; dtOut.textContent = "That date is out of range.";
        dtSaid.classList.add("bad"); dtSaid.textContent = "That date is out of range."; return;
      }
      dtMoved = moved;
      const early = a <= b ? a : b, late = a <= b ? b : a;
      const days = Math.round((late - early) / DAY);
      const signed = Math.round((b - a) / DAY);
      let totalMonths = (late.getUTCFullYear() - early.getUTCFullYear()) * 12 + (late.getUTCMonth() - early.getUTCMonth());
      if (late.getUTCDate() < early.getUTCDate()) totalMonths -= 1;
      totalMonths = Math.max(0, totalMonths);
      const anchor = addMonthsDate(early, totalMonths);
      const leftover = Math.round((late - anchor) / DAY);
      const years = Math.floor(totalMonths / 12), months = totalMonths % 12;
      const weekdays = weekdaysBetween(early, late);
      const fa = facts(a), fb = facts(b);
      const sign = amount >= 0 ? "+" : "";
      const unitName = unit === "business" ? "business days" : unit;
      const lines = [
        ...factsLines("START", fa), "",
        ...factsLines("END", fb), "",
        "BETWEEN",
        `  ${days} day${days === 1 ? "" : "s"} (${Math.floor(days / 7)} weeks and ${days % 7} days), ${weekdays} weekdays and ${days - weekdays} weekend days`,
        `  Calendar: ${years} year${years === 1 ? "" : "s"}, ${months} month${months === 1 ? "" : "s"}, ${leftover} day${leftover === 1 ? "" : "s"}`,
        `  Hours: ${(days * 24).toLocaleString("en-US")}   Minutes: ${(days * 1440).toLocaleString("en-US")}`,
        ...(a > b ? ["  (The end date is earlier than the start date.)"] : []),
        "",
        `START ${sign}${amount} ${unitName}`,
        `  ${longOf(moved)}  (${isoOf(moved)})  -  ISO week ${String(isoWeek(moved).week).padStart(2, "0")}`
      ];
      dtReport = lines.join("\n");
      dtOut.textContent = dtReport;
      dtSaid.textContent = `${Math.abs(signed)} days apart. Nothing leaves this tab.`;
    };
    const setToday = () => {
      const now = new Date();
      const today = utcDate(now.getFullYear(), now.getMonth(), now.getDate());
      dtStart.value = isoOf(today);
      dtEnd.value = isoOf(new Date(today.getTime() + 30 * DAY));
      draw();
    };
    dtStart.addEventListener("input", draw);
    dtEnd.addEventListener("input", draw);
    dtAmount.addEventListener("input", draw);
    dtUnit.addEventListener("change", draw);
    one("#dt-swap").addEventListener("click", () => { const was = dtStart.value; dtStart.value = dtEnd.value; dtEnd.value = was; draw(); });
    one("#dt-use").addEventListener("click", () => {
      draw();
      if (!dtMoved) return;
      dtEnd.value = isoOf(dtMoved);
      draw();
      dtSaid.textContent = `End date is now ${isoOf(dtMoved)}.`;
    });
    one("#dt-today").addEventListener("click", setToday);
    one("#dt-copy").addEventListener("click", async () => {
      if (!dtReport) { dtSaid.textContent = "Fix the dates first."; dtSaid.classList.add("bad"); return; }
      const ok = await copy(dtReport);
      dtSaid.classList.toggle("bad", !ok);
      dtSaid.textContent = ok ? "Copied the date results." : "Could not copy. Select the results and copy them by hand.";
    });
    setToday();
  }

  // ---- Gradient lab
  const grStops = one("#gr-stops");
  if (grStops) {
    const grKind = one("#gr-kind"), grAngle = one("#gr-angle"), grPreset = one("#gr-preset"), grPreview = one("#gr-preview"), grCss = one("#gr-css"), grSaid = one("#gr-said");
    const HEX = /^[0-9a-f]+$/;
    const GR_PRESETS = {
      "Nebula": [["#2eb4ff", "#8a5ae0", "#ff2a55"], "Linear", 135],
      "Sunset": [["#ffb347", "#ff5e62", "#7a1f6b"], "Linear", 120],
      "Aurora": [["#9affd8", "#5ad0ff", "#7a6aff", "#ff5ad0"], "Linear", 45],
      "Ocean": [["#0b3d91", "#1e88e5", "#7fe7ff"], "Radial", 0],
      "Ember": [["#2a0a0a", "#ff5e3a", "#ffd27a"], "Radial", 0],
      "Candy": [["#ff9de2", "#b388ff", "#7ad7ff"], "Linear", 160],
      "Mint": [["#d9fff2", "#6ee7b7", "#0f766e"], "Linear", 90],
      "Midnight": [["#050816", "#1b2a6b", "#6a3dcf"], "Linear", 200],
      "Tie-dye": [["#36aef8", "#8a5ae0", "#f62f5b", "#ffd166", "#36aef8"], "Conic", 0],
      "Halo": [["#e8f1ff", "#7d9cff", "#241a5c"], "Conic", 90]
    };
    const normHex = (text) => {
      let raw = String(text || "").trim().toLowerCase();
      if (raw.startsWith("#")) raw = raw.slice(1);
      if (raw.length === 3 && HEX.test(raw)) raw = [...raw].map((c) => c + c).join("");
      if (raw.length !== 6 || !HEX.test(raw)) throw new Error(`'${String(text).trim()}' is not a hex color. Try #2eb4ff or #2bf.`);
      return `#${raw}`;
    };
    const parseStops = (text) => {
      const parts = String(text || "").trim().split(/[\s,;]+/).filter(Boolean);
      if (!parts.length) throw new Error("Type 2 to 6 hex colors like #2eb4ff, #8a5ae0, #ff2a55.");
      if (parts.length < 2) throw new Error("A gradient needs at least two colors, like #2eb4ff, #ff2a55.");
      if (parts.length > 6) throw new Error("Use up to six colors so the gradient stays readable.");
      return parts.map(normHex);
    };
    const normAngle = (value) => {
      const raw = String(value === undefined || value === null ? "" : value).trim().toLowerCase().replace("deg", "").trim();
      const number = Number(raw);
      if (raw === "" || !Number.isFinite(number)) throw new Error("Type an angle in degrees, like 135.");
      return ((Math.round(number) % 360) + 360) % 360;
    };
    const stopsFor = (colors, kind) => {
      const list = colors.slice();
      if (kind === "Conic" && list[list.length - 1] !== list[0]) list.push(list[0]);
      return list.map((color, index) => [color, Math.round(index * 10000 / (list.length - 1)) / 100]);
    };
    const cssFor = (colors, kind, angle) => {
      const parts = stopsFor(colors, kind).map(([color, percent]) => `${color} ${Number(percent.toFixed(2))}%`);
      if (kind === "Radial") return `radial-gradient(circle at 50% 50%, ${parts.join(", ")})`;
      if (kind === "Conic") return `conic-gradient(from ${angle}deg at 50% 50%, ${parts.join(", ")})`;
      return `linear-gradient(${angle}deg, ${parts.join(", ")})`;
    };
    const hexRgb = (color) => { const t = normHex(color); return [parseInt(t.slice(1, 3), 16), parseInt(t.slice(3, 5), 16), parseInt(t.slice(5, 7), 16)]; };
    const rgbHex = (rgb) => `#${rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")}`;
    const mixColor = (a, b, amount) => { const x = hexRgb(a), y = hexRgb(b); return rgbHex(x.map((v, i) => v + (y[i] - v) * amount)); };
    const hslHex = (h, s, l) => {
      h = (((h % 360) + 360) % 360) / 360;
      const q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
      const part = (t) => {
        t = ((t % 1) + 1) % 1;
        if (t < 1 / 6) return p + (q - p) * 6 * t;
        if (t < 1 / 2) return q;
        if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
        return p;
      };
      return rgbHex([part(h + 1 / 3), part(h), part(h - 1 / 3)].map((v) => v * 255));
    };
    let grText = "", grColors = [], grKindNow = "Linear", grTurn = 135;
    const syncPreset = (colors, kind, angle) => {
      grPreset.value = "Custom";
      for (const [name, [presetColors, presetKind, presetAngle]] of Object.entries(GR_PRESETS)) {
        if (presetKind === kind && normAngle(presetAngle) === angle && presetColors.length === colors.length && presetColors.every((c, i) => c === colors[i])) {
          grPreset.value = name; break;
        }
      }
    };
    const draw = () => {
      grSaid.classList.remove("bad");
      let colors;
      try { colors = parseStops(grStops.value); } catch (error) {
        grCss.textContent = ""; grText = ""; grColors = [];
        grSaid.classList.add("bad"); grSaid.textContent = error.message; return;
      }
      let angle;
      try { angle = normAngle(grAngle.value); } catch (error) {
        grCss.textContent = ""; grText = ""; grColors = [];
        grSaid.classList.add("bad"); grSaid.textContent = error.message; return;
      }
      const kind = grKind.value;
      const value = cssFor(colors, kind, angle);
      grColors = colors; grKindNow = kind; grTurn = angle;
      grText = `/* Gradient lab - ${kind.toLowerCase()}, ${angle}deg */\n.gradient {\n  background: ${value};\n}`;
      grPreview.style.background = value;
      grCss.textContent = grText;
      syncPreset(colors, kind, angle);
      grSaid.textContent = `${kind} - ${colors.length} colors - ${angle} deg. Nothing leaves this tab.`;
    };
    grPreset.addEventListener("change", () => {
      const picked = GR_PRESETS[grPreset.value];
      if (!picked) return;
      const [colors, kind, angle] = picked;
      grStops.value = colors.join(", ");
      grKind.value = kind;
      grAngle.value = String(angle);
      draw();
    });
    grStops.addEventListener("input", draw);
    grKind.addEventListener("change", draw);
    grAngle.addEventListener("input", draw);
    one("#gr-reverse").addEventListener("click", () => {
      try { grStops.value = parseStops(grStops.value).reverse().join(", "); draw(); } catch (error) { grSaid.classList.add("bad"); grSaid.textContent = error.message; }
    });
    one("#gr-add").addEventListener("click", () => {
      draw();
      if (!grColors.length) return;
      if (grColors.length >= 6) { grSaid.classList.add("bad"); grSaid.textContent = "A gradient can have up to six colors."; return; }
      const fresh = mixColor(grColors[grColors.length - 2], grColors[grColors.length - 1], 0.5);
      grStops.value = [...grColors, fresh].join(", ");
      draw();
      grSaid.textContent = `Added ${fresh.toUpperCase()}.`;
    });
    one("#gr-remove").addEventListener("click", () => {
      draw();
      if (!grColors.length) return;
      if (grColors.length <= 2) { grSaid.classList.add("bad"); grSaid.textContent = "A gradient needs at least two colors."; return; }
      grStops.value = grColors.slice(0, -1).join(", ");
      draw();
    });
    one("#gr-random").addEventListener("click", () => {
      const start = Math.random() * 360, gap = 70 + Math.random() * 70;
      const colors = [0, 1, 2].map((i) => hslHex(start + i * gap + (Math.random() * 28 - 14), 0.62 + Math.random() * 0.3, 0.42 + Math.random() * 0.26));
      grStops.value = colors.join(", ");
      draw();
      grSaid.textContent = "New gradient colors.";
    });
    one("#gr-copy").addEventListener("click", async () => {
      if (!grText) { grSaid.textContent = "Fix the colors first."; grSaid.classList.add("bad"); return; }
      const ok = await copy(grText);
      grSaid.classList.toggle("bad", !ok);
      grSaid.textContent = ok ? "Copied the gradient CSS." : "Could not copy. Select the CSS and copy it by hand.";
    });
    draw();
  }

  // ---- Lorem lab
  const lrKind = one("#lr-kind");
  if (lrKind) {
    const lrCount = one("#lr-count"), lrStart = one("#lr-start"), lrHtml = one("#lr-html"), lrOut = one("#lr-out"), lrSaid = one("#lr-said");
    const lrUuidCount = one("#lr-uuid-count"), lrUpper = one("#lr-upper"), lrBraces = one("#lr-braces"), lrUuids = one("#lr-uuids");
    const LR_WORDS = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore magna aliqua ut enim ad minim veniam quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat duis aute irure in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur excepteur sint occaecat cupidatat non proident sunt in culpa qui officia deserunt mollit anim id est laborum".split(/\s+/);
    const LR_LIMITS = { "Paragraphs": 20, "Sentences": 50, "Words": 300, "Bullet list": 50, "Numbered list": 50 };
    const lrEscape = (text) => String(text).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
    const lrFresh = (count, start) => {
      const made = [];
      for (let i = 0; i < Math.max(0, count); i += 1) {
        let word = LR_WORDS[Math.floor(Math.random() * LR_WORDS.length)];
        if (made.length && word === made[made.length - 1]) word = LR_WORDS[(LR_WORDS.indexOf(word) + 1) % LR_WORDS.length];
        made.push(word);
      }
      if (start && made.length >= 2) { made[0] = "lorem"; made[1] = "ipsum"; }
      return made;
    };
    const lrSentence = (start) => {
      const total = 7 + Math.floor(Math.random() * 8);
      let words;
      if (start) words = ["Lorem", "ipsum", "dolor", "sit", "amet", ...lrFresh(Math.max(0, total - 5), false)];
      else { words = lrFresh(total, false); words[0] = words[0].charAt(0).toUpperCase() + words[0].slice(1); }
      return `${words.join(" ")}.`;
    };
    const lrParagraph = (start) => {
      const parts = [];
      const many = 3 + Math.floor(Math.random() * 3);
      for (let i = 0; i < many; i += 1) parts.push(lrSentence(start && i === 0));
      return parts.join(" ");
    };
    const lrMake = (kind, count, start) => {
      if (kind === "Paragraphs") return Array.from({ length: count }, (_, i) => lrParagraph(start && i === 0)).join("\n\n");
      if (kind === "Sentences") return Array.from({ length: count }, (_, i) => lrSentence(start && i === 0)).join(" ");
      if (kind === "Words") return lrFresh(count, start).join(" ");
      if (kind === "Bullet list") return Array.from({ length: count }, (_, i) => `- ${lrFresh(3 + Math.floor(Math.random() * 5), start && i === 0).join(" ")}`).join("\n");
      return Array.from({ length: count }, (_, i) => `${i + 1}. ${lrFresh(3 + Math.floor(Math.random() * 5), start && i === 0).join(" ")}`).join("\n");
    };
    const lrHtmlOf = (text, kind) => {
      const raw = String(text || "").trim();
      if (!raw) return "";
      if (kind === "Bullet list") return `<ul>\n${raw.split(/\r?\n/).filter((line) => line.trim()).map((line) => `  <li>${lrEscape(line.replace(/^[-*]\s+/, ""))}</li>`).join("\n")}\n</ul>`;
      if (kind === "Numbered list") return `<ol>\n${raw.split(/\r?\n/).filter((line) => line.trim()).map((line) => `  <li>${lrEscape(line.replace(/^\d+[.)]\s+/, ""))}</li>`).join("\n")}\n</ol>`;
      const chunks = raw.split(/\n\s*\n/).map((chunk) => chunk.trim()).filter(Boolean);
      return chunks.map((chunk) => `<p>${lrEscape(chunk)}</p>`).join("\n");
    };
    let lrPlain = "", lrKindNow = "Paragraphs";
    const lrDraw = () => {
      const kind = lrKind.value, limit = LR_LIMITS[kind] || 50;
      const count = Number(lrCount.value);
      lrSaid.classList.remove("bad");
      try {
        if (!Number.isInteger(count) || count < 1) throw new Error("Type a whole number, like 3.");
        if (count > limit) throw new Error(`Use up to ${limit} ${kind.toLowerCase()} at a time.`);
        lrPlain = lrMake(kind, count, lrStart.checked);
        lrKindNow = kind;
        lrOut.textContent = lrHtml.checked ? lrHtmlOf(lrPlain, kind) : lrPlain;
        const wordCount = (lrPlain.match(/[A-Za-z]+/g) || []).length;
        lrSaid.textContent = `${count} ${kind.toLowerCase()} - ${wordCount} words. Nothing leaves this tab.`;
      } catch (error) {
        lrPlain = "";
        lrOut.textContent = "";
        lrSaid.classList.add("bad");
        lrSaid.textContent = error.message;
      }
    };
    const lrUuidOne = () => {
      if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
      const bytes = new Uint8Array(16);
      if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(bytes);
      else for (let i = 0; i < 16; i += 1) bytes[i] = Math.floor(Math.random() * 256);
      bytes[6] = (bytes[6] & 0x0f) | 0x40;
      bytes[8] = (bytes[8] & 0x3f) | 0x80;
      const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
      return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
    };
    const lrDrawUuids = () => {
      const count = Number(lrUuidCount.value);
      if (!Number.isInteger(count) || count < 1 || count > 50) { lrUuids.textContent = "Use 1 to 50 UUIDs."; return; }
      lrUuids.textContent = Array.from({ length: count }, () => {
        let value = lrUuidOne();
        if (lrUpper.checked) value = value.toUpperCase();
        if (lrBraces.checked) value = `{${value}}`;
        return value;
      }).join("\n");
    };
    lrKind.addEventListener("change", () => {
      const limit = LR_LIMITS[lrKind.value] || 50;
      lrCount.max = String(limit);
      if (Number(lrCount.value) > limit) lrCount.value = String(limit);
      lrDraw();
    });
    lrCount.addEventListener("input", lrDraw);
    lrStart.addEventListener("change", lrDraw);
    lrHtml.addEventListener("change", lrDraw);
    one("#lr-new").addEventListener("click", () => { lrDraw(); if (lrPlain) lrSaid.textContent = "New placeholder text. Nothing leaves this tab."; });
    one("#lr-copy").addEventListener("click", async () => {
      if (!lrPlain) { lrSaid.classList.add("bad"); lrSaid.textContent = "Fix the placeholder first."; return; }
      const ok = await copy(lrPlain);
      lrSaid.classList.toggle("bad", !ok);
      lrSaid.textContent = ok ? "Copied the placeholder text." : "Could not copy. Select the text and copy it by hand.";
    });
    one("#lr-copy-html").addEventListener("click", async () => {
      if (!lrPlain) { lrSaid.classList.add("bad"); lrSaid.textContent = "Fix the placeholder first."; return; }
      const ok = await copy(lrHtmlOf(lrPlain, lrKindNow));
      lrSaid.classList.toggle("bad", !ok);
      lrSaid.textContent = ok ? "Copied the HTML." : "Could not copy. Select the HTML and copy it by hand.";
    });
    lrUuidCount.addEventListener("input", lrDrawUuids);
    lrUpper.addEventListener("change", lrDrawUuids);
    lrBraces.addEventListener("change", lrDrawUuids);
    one("#lr-uuid-new").addEventListener("click", lrDrawUuids);
    one("#lr-uuid-copy").addEventListener("click", async () => {
      if (!lrUuids.textContent.trim()) { lrSaid.classList.add("bad"); lrSaid.textContent = "Make some UUIDs first."; return; }
      const ok = await copy(lrUuids.textContent);
      lrSaid.classList.toggle("bad", !ok);
      lrSaid.textContent = ok ? `Copied ${lrUuids.textContent.split("\n").length} UUIDs.` : "Could not copy. Select the UUIDs and copy them by hand.";
    });
    lrDraw();
    lrDrawUuids();
  }
  // ---- Chance lab
  const chKind = one("#ch-kind");
  if (chKind) {
    const chSides = one("#ch-sides"), chCount = one("#ch-count"), chMin = one("#ch-min"), chMax = one("#ch-max");
    const chList = one("#ch-list"), chOut = one("#ch-out"), chSaid = one("#ch-said"), chRoll = one("#ch-roll");
    const chDiceRow = one("#ch-dice-row"), chRangeRow = one("#ch-range-row"), chListRow = one("#ch-list-row");
    const chRand = (size) => {
      if (size <= 0) return 0;
      if (window.crypto && window.crypto.getRandomValues) {
        const limit = Math.floor(0x100000000 / size) * size, buf = new Uint32Array(1);
        let value;
        do { window.crypto.getRandomValues(buf); value = buf[0]; } while (value >= limit);
        return value % size;
      }
      return Math.floor(Math.random() * size);
    };
    const chInt = (low, high) => low + chRand(high - low + 1);
    const chChoices = () => chList.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
    const chTitle = () => ({ dice: "Roll dice", coin: "Flip a coin", number: "Draw a number", pick: "Pick one", shuffle: "Shuffle lines", color: "Make a color" }[chKind.value] || "Roll");
    const chShow = () => {
      const kind = chKind.value;
      chDiceRow.hidden = kind !== "dice";
      chRangeRow.hidden = kind !== "number";
      chListRow.hidden = kind !== "pick" && kind !== "shuffle";
      chRoll.textContent = chTitle();
    };
    const chDraw = () => {
      const kind = chKind.value;
      chShow();
      chSaid.classList.remove("bad");
      try {
        let result = "", note = "";
        if (kind === "dice") {
          const sides = parseInt(chSides.value, 10) || 6, count = Number(chCount.value);
          if (!Number.isInteger(count) || count < 1 || count > 6) throw new Error("Use 1 to 6 dice.");
          const rolls = Array.from({ length: count }, () => chInt(1, sides));
          const total = rolls.reduce((sum, value) => sum + value, 0);
          result = count > 1 ? `${rolls.join(" + ")} = ${total}` : String(total);
          note = `${count} d${sides} ${count === 1 ? "die" : "dice"}. Nothing leaves this tab.`;
        } else if (kind === "coin") {
          result = chRand(2) ? "Heads" : "Tails";
          note = "One fair coin, flipped in your browser.";
        } else if (kind === "number") {
          const lowRaw = Math.trunc(Number(chMin.value)), highRaw = Math.trunc(Number(chMax.value));
          if (!Number.isFinite(lowRaw) || !Number.isFinite(highRaw)) throw new Error("Type two whole numbers.");
          const low = Math.min(lowRaw, highRaw), high = Math.max(lowRaw, highRaw);
          if (high - low > 1000000000) throw new Error("Keep the range under a billion.");
          result = String(chInt(low, high));
          note = `A whole number from ${low} to ${high}.`;
        } else if (kind === "pick") {
          const choices = chChoices();
          if (!choices.length) throw new Error("Type a few choices, one on each line.");
          if (choices.length > 1000) throw new Error("Use up to 1000 choices.");
          result = choices[chRand(choices.length)];
          note = `Picked one from ${choices.length} choices.`;
        } else if (kind === "shuffle") {
          const lines = chChoices();
          if (!lines.length) throw new Error("Type a few lines to shuffle.");
          if (lines.length > 1000) throw new Error("Use up to 1000 lines.");
          for (let i = lines.length - 1; i > 0; i -= 1) {
            const j = chRand(i + 1);
            [lines[i], lines[j]] = [lines[j], lines[i]];
          }
          result = lines.join("\n");
          note = `Shuffled ${lines.length} lines.`;
        } else {
          result = `#${chInt(0, 0xffffff).toString(16).padStart(6, "0").toUpperCase()}`;
          note = "A random hex color.";
        }
        chOut.textContent = result;
        chSaid.textContent = note;
      } catch (error) {
        chOut.textContent = "";
        chSaid.classList.add("bad");
        chSaid.textContent = error.message;
      }
    };
    chKind.addEventListener("change", chDraw);
    [chSides, chCount, chMin, chMax].forEach((field) => field.addEventListener(field.tagName === "SELECT" ? "change" : "input", chDraw));
    chList.addEventListener("input", () => { chOut.textContent = ""; chSaid.classList.remove("bad"); chSaid.textContent = "Press " + chTitle() + "."; });
    chRoll.addEventListener("click", chDraw);
    one("#ch-copy").addEventListener("click", async () => {
      if (!chOut.textContent.trim()) { chSaid.classList.add("bad"); chSaid.textContent = "Roll or pick something first."; return; }
      const ok = await copy(chOut.textContent);
      chSaid.classList.toggle("bad", !ok);
      chSaid.textContent = ok ? "Copied the result." : "Could not copy. Select the result and copy it by hand.";
    });
    chDraw();
  }
  // ---- Data lab
  const dlInput = one("#dl-input");
  if (dlInput) {
    const dlMode = one("#dl-mode"), dlOut = one("#dl-out"), dlSaid = one("#dl-said"), dlRun = one("#dl-run");
    const dlB64Bytes = (bytes) => {
      let binary = "";
      bytes.forEach((byte) => { binary += String.fromCharCode(byte); });
      return btoa(binary);
    };
    const dlB64Text = (text) => dlB64Bytes(new TextEncoder().encode(text));
    const dlFromB64 = (text) => {
      const clean = text.trim().replace(/\s+/g, "").replace(/-/g, "+").replace(/_/g, "/");
      if (!clean || !/^[A-Za-z0-9+/]*={0,2}$/.test(clean)) throw new Error("That does not look like Base64.");
      let binary;
      try { binary = atob(clean); } catch (e) { throw new Error("That Base64 is not complete."); }
      const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
      try { return new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
      catch (e) { throw new Error("The decoded bytes are not valid UTF-8 text."); }
    };
    const dlJwt = (text) => {
      const token = text.trim().replace(/^Bearer\s+/i, "");
      const parts = token.split(".");
      if (parts.length < 2) throw new Error("Paste a JWT token, like header.payload.signature.");
      const readPart = (part, name) => {
        try { return JSON.stringify(JSON.parse(dlFromB64(part)), null, 2); }
        catch (e) { throw new Error(`The ${name} of that token could not be read as JSON.`); }
      };
      return `Header\n${readPart(parts[0], "header")}\n\nPayload\n${readPart(parts[1], "payload")}`;
    };
    const dlRunNow = () => {
      dlSaid.classList.remove("bad");
      try {
        const text = dlInput.value, mode = dlMode.value;
        let result = "", note = "Nothing leaves this tab.";
        if (mode === "pretty") { result = JSON.stringify(JSON.parse(text), null, 2); note = "Tidied the JSON."; }
        else if (mode === "min") { result = JSON.stringify(JSON.parse(text)); note = "Made the JSON as small as it goes."; }
        else if (mode === "b64e") { result = dlB64Text(text); note = "Encoded the text as Base64."; }
        else if (mode === "b64d") { result = dlFromB64(text); note = "Decoded the Base64."; }
        else if (mode === "urle") { result = encodeURIComponent(text); note = "Encoded the text for a link."; }
        else if (mode === "urld") { result = decodeURIComponent(text.trim()); note = "Decoded the link text."; }
        else { result = dlJwt(text); note = "Read the token. Its signature is never trusted or checked here."; }
        dlOut.textContent = result;
        dlSaid.textContent = note;
      } catch (error) {
        dlOut.textContent = "";
        dlSaid.classList.add("bad");
        dlSaid.textContent = error.message;
      }
    };
    dlMode.addEventListener("change", dlRunNow);
    dlRun.addEventListener("click", dlRunNow);
    dlInput.addEventListener("input", () => {
      dlOut.textContent = "";
      dlSaid.classList.remove("bad");
      dlSaid.textContent = "Press Run to transform the text.";
    });
    one("#dl-copy").addEventListener("click", async () => {
      if (!dlOut.textContent.trim()) { dlSaid.classList.add("bad"); dlSaid.textContent = "Press Run first."; return; }
      const ok = await copy(dlOut.textContent);
      dlSaid.classList.toggle("bad", !ok);
      dlSaid.textContent = ok ? "Copied the result." : "Could not copy. Select the result and copy it by hand.";
    });
    dlRunNow();
  }
  // ---- Vision lab
  const vlColor = one("#vl-color");
  if (vlColor) {
    const vlRows = one("#vl-rows"), vlSaid = one("#vl-said"), vlStrength = one("#vl-strength");
    const vlKinds = ["Protanopia", "Deuteranopia", "Tritanopia", "Achromatopsia"];
    const vlMatrices = {
      Protanopia: [[0.56667, 0.43333, 0], [0.55833, 0.44167, 0], [0, 0.24167, 0.75833]],
      Deuteranopia: [[0.625, 0.375, 0], [0.7, 0.3, 0], [0, 0.3, 0.7]],
      Tritanopia: [[0.95, 0.05, 0], [0, 0.43333, 0.56667], [0, 0.475, 0.525]],
      Achromatopsia: [[0.2126, 0.7152, 0.0722], [0.2126, 0.7152, 0.0722], [0.2126, 0.7152, 0.0722]],
    };
    const vlNormalize = (text) => {
      let raw = String(text || "").trim().toLowerCase();
      if (raw.startsWith("#")) raw = raw.slice(1);
      if (/^[0-9a-f]{3}$/.test(raw)) raw = raw.split("").map((ch) => ch + ch).join("");
      if (!/^[0-9a-f]{6}$/.test(raw)) throw new Error("Type a hex color like #2eb4ff.");
      return "#" + raw;
    };
    const vlRgb = (hex) => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
    const vlHex = (rgb) => "#" + rgb.map((value) => Math.max(0, Math.min(255, Math.round(value))).toString(16).padStart(2, "0")).join("");
    const vlSim = (hex, kind, strength = 1) => {
      const [r, g, b] = vlRgb(hex), m = vlMatrices[kind], original = [r, g, b];
      const made = [0, 1, 2].map((row) => {
        const full = m[row][0] * r + m[row][1] * g + m[row][2] * b;
        return original[row] + (full - original[row]) * strength;
      });
      return vlHex(made);
    };
    const vlChannel = (value) => {
      const c = value / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    };
    const vlLum = (hex) => { const [r, g, b] = vlRgb(hex); return 0.2126 * vlChannel(r) + 0.7152 * vlChannel(g) + 0.0722 * vlChannel(b); };
    const vlRatio = (a, b) => { const high = Math.max(vlLum(a), vlLum(b)), low = Math.min(vlLum(a), vlLum(b)); return (high + 0.05) / (low + 0.05); };
    const vlSummary = (hex) => `white ${vlRatio(hex, "#ffffff").toFixed(1)} · dark ${vlRatio(hex, "#0b1124").toFixed(1)}`;
    let vlResult = null;
    const vlRender = () => {
      vlSaid.classList.remove("bad");
      let original;
      try { original = vlNormalize(vlColor.value); }
      catch (error) { vlResult = null; vlSaid.classList.add("bad"); vlSaid.textContent = error.message; return; }
      const strength = vlStrength ? Math.max(0, Math.min(1, Number(vlStrength.value) || 1)) : 1;
      const colors = { Original: original };
      vlKinds.forEach((kind) => { colors[kind] = vlSim(original, kind, strength); });
      vlResult = colors;
      vlRows.textContent = "";
      ["Original", ...vlKinds].forEach((name) => {
        const row = document.createElement("div");
        row.className = "vl-row";
        const label = document.createElement("span");
        label.className = "vl-name";
        label.textContent = name;
        const swatch = document.createElement("span");
        swatch.className = "vl-swatch";
        swatch.style.background = colors[name];
        const code = document.createElement("code");
        code.className = "vl-code";
        code.textContent = colors[name];
        const info = document.createElement("span");
        info.className = "small vl-info";
        info.textContent = vlSummary(colors[name]);
        row.append(label, swatch, code, info);
        vlRows.append(row);
      });
      vlSaid.textContent = "Updated every version of " + original + ".";
    };
    vlColor.addEventListener("input", vlRender);
    if (vlStrength) vlStrength.addEventListener("change", vlRender);
    one("#vl-random").addEventListener("click", () => {
      vlColor.value = "#" + Math.floor(Math.random() * 0x1000000).toString(16).padStart(6, "0");
      vlRender();
    });
    one("#vl-copy").addEventListener("click", async () => {
      if (!vlResult) { vlSaid.classList.add("bad"); vlSaid.textContent = "Type a valid hex color first."; return; }
      const text = ["Original: " + vlResult.Original, ...vlKinds.map((kind) => kind + ": " + vlResult[kind])].join("\n");
      const ok = await copy(text);
      vlSaid.classList.toggle("bad", !ok);
      vlSaid.textContent = ok ? "Copied the original and every simulated color." : "Could not copy. Select the colors and copy them by hand.";
    });
    vlRender();
  }
  // ---- Picture lab
  const plFile = one("#pl-file");
  if (plFile) {
    const canvas = one("#pl-canvas"), ctx = canvas && canvas.getContext("2d");
    const plW = one("#pl-w"), plH = one("#pl-h"), plLock = one("#pl-lock"), plRot = one("#pl-rot"), plFmt = one("#pl-fmt"), plQ = one("#pl-q");
    const plDownload = one("#pl-download"), plReset = one("#pl-reset"), plSaid = one("#pl-said"), plStage = canvas && canvas.parentElement;
    let plImage = null, plNatW = 0, plNatH = 0;
    const plName = () => (plFmt.value === "image/jpeg" ? "JPG" : plFmt.value === "image/webp" ? "WebP" : "PNG");
    const plTurn = () => ((Number(plRot.value) || 0) % 360 + 360) % 360;
    const plNatural = () => (plTurn() === 90 || plTurn() === 270 ? [plNatH, plNatW] : [plNatW, plNatH]);
    const plFit = (w, h, most) => {
      const side = Math.max(w, h);
      if (side <= most) return [w, h];
      const k = most / side;
      return [Math.max(1, Math.round(w * k)), Math.max(1, Math.round(h * k))];
    };
    const plSay = (text, bad = false) => {
      if (!plSaid) return;
      plSaid.classList.toggle("bad", bad);
      plSaid.textContent = text;
    };
    const plDraw = () => {
      if (!plImage || !ctx) return;
      const w = Math.max(1, Math.min(4096, Math.round(Number(plW.value) || 1)));
      const h = Math.max(1, Math.min(4096, Math.round(Number(plH.value) || 1)));
      canvas.width = w;
      canvas.height = h;
      ctx.clearRect(0, 0, w, h);
      if (plFmt.value === "image/jpeg") {
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, w, h);
      }
      const turn = plTurn();
      const [dw, dh] = turn === 90 || turn === 270 ? [h, w] : [w, h];
      ctx.save();
      ctx.translate(w / 2, h / 2);
      ctx.rotate(turn * Math.PI / 180);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(plImage, -dw / 2, -dh / 2, dw, dh);
      ctx.restore();
      if (plDownload) plDownload.disabled = false;
      plSay(`Copy ready: ${w} x ${h} ${plName()}. Download it when you like it.`);
    };
    const plKeep = (changed) => {
      if (!plLock.checked || !plImage) return;
      const [nw, nh] = plNatural();
      if (changed === "w") {
        const w = Math.max(1, Math.min(4096, Number(plW.value) || 1));
        plW.value = String(Math.round(w));
        plH.value = String(Math.max(1, Math.min(4096, Math.round(w * nh / nw))));
      } else if (changed === "h") {
        const h = Math.max(1, Math.min(4096, Number(plH.value) || 1));
        plH.value = String(Math.round(h));
        plW.value = String(Math.max(1, Math.min(4096, Math.round(h * nw / nh))));
      }
    };
    const plTake = (file) => {
      if (!file) return;
      if (!file.type.startsWith("image/")) { plSay("That file is not a picture this browser can read.", true); return; }
      const reader = new FileReader();
      reader.onload = () => {
        const next = new Image();
        next.onload = () => {
          plImage = next;
          plNatW = next.naturalWidth;
          plNatH = next.naturalHeight;
          plRot.value = "0";
          const [w, h] = plFit(plNatW, plNatH, 2400);
          plW.value = String(w);
          plH.value = String(h);
          plDraw();
        };
        next.onerror = () => { plImage = null; if (plDownload) plDownload.disabled = true; plSay("That picture could not be opened.", true); };
        next.src = reader.result;
      };
      reader.onerror = () => plSay("That picture could not be read.", true);
      reader.readAsDataURL(file);
    };
    plFile.addEventListener("change", () => { plTake(plFile.files && plFile.files[0]); plFile.value = ""; });
    if (plStage) {
      plStage.addEventListener("dragover", (event) => { event.preventDefault(); plStage.classList.add("over"); });
      plStage.addEventListener("dragleave", () => plStage.classList.remove("over"));
      plStage.addEventListener("drop", (event) => {
        event.preventDefault();
        plStage.classList.remove("over");
        const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
        plTake(file);
      });
    }
    plW.addEventListener("input", () => { plKeep("w"); plDraw(); });
    plH.addEventListener("input", () => { plKeep("h"); plDraw(); });
    plLock.addEventListener("change", () => { plKeep("w"); plDraw(); });
    plRot.addEventListener("change", () => {
      if (plImage && plLock.checked) {
        const [w, h] = plFit(...plNatural(), 2400);
        plW.value = String(w);
        plH.value = String(h);
      }
      plDraw();
    });
    plFmt.addEventListener("change", () => { if (plQ) plQ.disabled = plFmt.value === "image/png"; plDraw(); });
    if (plQ) plQ.addEventListener("input", () => { if (plImage) plSay(`Quality ${Math.round(Number(plQ.value) * 100)}% for ${plName()}.`); });
    if (plReset) plReset.addEventListener("click", () => {
      if (!plImage) return;
      const [w, h] = plFit(plNatW, plNatH, 4096);
      plRot.value = "0";
      plW.value = String(w);
      plH.value = String(h);
      plDraw();
    });
    if (plDownload) plDownload.addEventListener("click", () => {
      if (!plImage) { plSay("Choose a picture first.", true); return; }
      plDraw();
      const ext = plFmt.value === "image/jpeg" ? "jpg" : plFmt.value === "image/webp" ? "webp" : "png";
      let address = "";
      try { address = canvas.toDataURL(plFmt.value, plFmt.value === "image/png" ? undefined : Number(plQ.value)); }
      catch (error) { plSay("This browser could not make that copy. Try PNG.", true); return; }
      const link = document.createElement("a");
      link.href = address;
      link.download = `picture-${canvas.width}x${canvas.height}.${ext}`;
      document.body.append(link);
      link.click();
      link.remove();
      plSay(`Saved ${canvas.width} x ${canvas.height} as ${plName()}.`);
    });
    plDraw();
  }


  // ---- Table lab
  {
    const tlSource = one("#tl-source");
    if (tlSource) {
      const tlOut = one("#tl-out"), tlStats = one("#tl-stats"), tlSaid = one("#tl-said");
      const tlSort = one("#tl-sort"), tlOrder = one("#tl-order"), tlKeep = one("#tl-keep"), tlHeader = one("#tl-header"), tlCopy = one("#tl-copy");
      const tlSeps = [",", "\t", ";", "|"];
      const tlDetect = (text) => {
        const sample = text.split(/\r?\n/).filter((line) => line.trim()).slice(0, 5);
        let best = ",", bestCount = 0;
        for (const sep of tlSeps) {
          const count = sample.reduce((sum, line) => sum + line.split(sep).length - 1, 0);
          if (count > bestCount) { best = sep; bestCount = count; }
        }
        return best;
      };
      const tlSplit = (text, sep) => {
        const rows = [];
        let row = [], field = "", quoted = false;
        for (let i = 0; i < text.length; i += 1) {
          const ch = text[i];
          if (quoted) {
            if (ch === '"') {
              if (text[i + 1] === '"') { field += '"'; i += 1; } else quoted = false;
            } else field += ch;
          } else if (ch === '"' && field === "") quoted = true;
          else if (ch === sep) { row.push(field.trim()); field = ""; }
          else if (ch === "\n" || ch === "\r") {
            if (ch === "\r" && text[i + 1] === "\n") i += 1;
            row.push(field.trim()); field = "";
            if (row.some((cell) => cell !== "")) rows.push(row);
            row = [];
          } else field += ch;
        }
        if (quoted) throw new Error("Could not read that table: there is an unclosed quote.");
        if (field !== "" || row.length) {
          row.push(field.trim());
          if (row.some((cell) => cell !== "")) rows.push(row);
        }
        return rows;
      };
      const tlParse = (text, useHeader) => {
        if (!text.trim()) throw new Error("Paste a table first, or open a CSV or TSV file.");
        const sep = tlDetect(text);
        const lines = tlSplit(text, sep);
        if (!lines.length) throw new Error("Paste a table first, or open a CSV or TSV file.");
        const width = Math.max(...lines.map((r) => r.length));
        const padded = lines.map((r) => [...r, ...Array(width - r.length).fill("")]);
        let headers, rows;
        if (useHeader) {
          headers = padded[0].map((cell, i) => cell.trim() || `Column ${i + 1}`);
          rows = padded.slice(1);
        } else {
          headers = Array.from({ length: width }, (_, i) => `Column ${i + 1}`);
          rows = padded;
        }
        if (!rows.length) throw new Error("That table has a header but no rows yet.");
        return { headers, rows, sep };
      };
      const tlNumber = (value) => {
        const raw = String(value ?? "").trim().replace(/[, $€£%]/g, "");
        if (!raw) return null;
        const num = Number(raw);
        return Number.isFinite(num) ? num : null;
      };
      const tlCompare = (a, b) => {
        const na = tlNumber(a), nb = tlNumber(b);
        if (na !== null && nb !== null) return na - nb;
        if (na !== null) return -1;
        if (nb !== null) return 1;
        return String(a ?? "").trim().toLowerCase().localeCompare(String(b ?? "").trim().toLowerCase());
      };
      const tlFmt = (value) => Math.abs(value - Math.round(value)) < 1e-9
        ? Math.round(value).toLocaleString("en-US")
        : value.toLocaleString("en-US", { maximumFractionDigits: 2 });
      const tlRender = (headers, rows) => {
        const widths = headers.map((name, i) => Math.max(name.length, ...rows.map((r) => (r[i] || "").length)));
        const lines = [
          headers.map((name, i) => name.padEnd(widths[i])).join("  "),
          widths.map((w) => "-".repeat(w)).join("  "),
        ];
        rows.forEach((row) => lines.push(headers.map((_, i) => (row[i] || "").padEnd(widths[i])).join("  ")));
        return lines.join("\n");
      };
      const tlCsv = (headers, rows) => {
        const cell = (value) => /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
        return [headers, ...rows].map((row) => row.map(cell).join(",")).join("\n");
      };
      let tlCurrent = "";
      const tlFill = (names) => {
        const previous = tlSort.value;
        tlSort.innerHTML = "";
        for (const name of names) {
          const option = document.createElement("option");
          option.value = name; option.textContent = name;
          tlSort.append(option);
        }
        if (names.includes(previous)) tlSort.value = previous;
      };
      const tlUpdate = () => {
        try {
          const { headers, rows, sep } = tlParse(tlSource.value, tlHeader.checked);
          tlFill(["Nothing", ...headers]);
          const picked = tlSort.value;
          let visible = rows.map((row) => [...row]);
          if (picked && picked !== "Nothing" && headers.includes(picked)) {
            const col = headers.indexOf(picked), dir = tlOrder.value === "1" ? -1 : 1;
            visible = visible.map((row, i) => ({ row, i }))
              .sort((a, b) => tlCompare(a.row[col], b.row[col]) * dir || a.i - b.i)
              .map((one) => one.row);
          }
          const words = tlKeep.value.toLowerCase().split(/\s+/).filter(Boolean);
          if (words.length) visible = visible.filter((row) => words.every((word) => row.some((cell) => cell.toLowerCase().includes(word))));
          tlCurrent = tlCsv(headers, visible);
          tlOut.textContent = tlRender(headers, visible);
          tlStats.textContent = headers.map((name, i) => {
            const filled = visible.map((row) => (row[i] || "").trim()).filter(Boolean);
            const nums = filled.map(tlNumber).filter((value) => value !== null);
            let line = `${name}: ${filled.length} filled, ${new Set(filled).size} unique`;
            if (filled.length && nums.length === filled.length) {
              const sum = nums.reduce((a, b) => a + b, 0);
              line += ` - sum ${tlFmt(sum)} - avg ${tlFmt(sum / nums.length)} - min ${tlFmt(Math.min(...nums))} - max ${tlFmt(Math.max(...nums))}`;
            }
            return line;
          }).join("\n");
          const extra = tlKeep.value.trim() ? ` Showing ${visible.length} after Keep only.` : "";
          const sepName = sep === "\t" ? "Tab" : sep === ";" ? "Semicolon" : sep === "|" ? "Pipe" : "Comma";
          tlSaid.classList.remove("bad");
          tlSaid.textContent = `${visible.length} rows, ${headers.length} columns.${extra} ${sepName} separated. Nothing leaves this tab.`;
        } catch (error) {
          tlCurrent = "";
          tlOut.textContent = ""; tlStats.textContent = "";
          tlFill(["Nothing"]);
          tlSaid.classList.add("bad");
          tlSaid.textContent = error.message;
        }
      };
      [tlSource, tlKeep].forEach((field) => field.addEventListener("input", tlUpdate));
      [tlSort, tlOrder, tlHeader].forEach((field) => field.addEventListener("change", tlUpdate));
      tlCopy.addEventListener("click", async () => {
        if (!tlCurrent) { tlSaid.classList.add("bad"); tlSaid.textContent = "There is no table to copy yet."; return; }
        const ok = await copy(tlCurrent);
        tlSaid.classList.toggle("bad", !ok);
        tlSaid.textContent = ok ? "Copied the rows you see as CSV." : "Could not copy. Select the preview and copy it by hand.";
      });
      tlUpdate();
    }
  }

  // ---- Chart lab
  {
    const clSource = one("#cl-source");
    if (clSource) {
      const clKind = one("#cl-kind"), clTitle = one("#cl-title"), clCanvas = one("#cl-canvas"), clSaid = one("#cl-said");
      const clDownload = one("#cl-download"), clCopy = one("#cl-copy");
      const clCtx = clCanvas ? clCanvas.getContext("2d") : null;
      const clColors = () => {
        const style = getComputedStyle(document.documentElement);
        return ["--a", "--b", "--c"].map((name, i) => (style.getPropertyValue(name).trim() || ["#2eb4ff", "#8a5ae0", "#ff2a55"][i]));
      };
      const clRgb = (hex) => {
        let value = String(hex).trim().replace("#", "");
        if (value.length === 3) value = value.split("").map((ch) => ch + ch).join("");
        if (!/^[0-9a-f]{6}$/i.test(value)) value = "2eb4ff";
        return [parseInt(value.slice(0, 2), 16), parseInt(value.slice(2, 4), 16), parseInt(value.slice(4, 6), 16)];
      };
      const clMix = (a, b, t) => {
        const x = clRgb(a), y = clRgb(b);
        return `rgb(${Math.round(x[0] + (y[0] - x[0]) * t)}, ${Math.round(x[1] + (y[1] - x[1]) * t)}, ${Math.round(x[2] + (y[2] - x[2]) * t)})`;
      };
      const clPalette = (count) => {
        const base = clColors();
        const recipe = [...base];
        for (const [i, j] of [[0, 1], [1, 2], [2, 0]]) for (const t of [0.25, 0.5, 0.75]) recipe.push(clMix(base[i], base[j], t));
        const out = [];
        while (out.length < Math.max(1, count)) out.push(...recipe);
        return out.slice(0, Math.max(1, count));
      };
      const clParseNum = (raw) => {
        let text = String(raw ?? "").trim().replace(/[_\s]/g, "");
        if (!text) return null;
        if (/^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$/.test(text)) text = text.replace(/,/g, "");
        else if (/^[-+]?\d+,\d+$/.test(text)) text = text.replace(",", ".");
        if (!/^[-+]?(\d+(\.\d+)?|\.\d+)$/.test(text)) return null;
        const num = Number(text);
        return Number.isFinite(num) ? num : null;
      };
      const clParse = (text) => {
        const points = [];
        for (const raw of text.split(/\r?\n/)) {
          const line = raw.trim();
          if (!line || line.startsWith("#")) continue;
          let name = "", value = null;
          const alone = clParseNum(line);
          if (alone !== null) { name = String(points.length + 1); value = alone; }
          else {
            const split = line.match(/^(.*?)[,;\t|]\s*([-+]?\d[\d,_ ]*(?:\.\d+)?)\s*$/);
            if (split && split[1].trim()) { name = split[1].trim(); value = clParseNum(split[2]); }
            if (value === null) {
              const parts = line.match(/^(.*\S)\s+(\S+)$/);
              if (parts) { const num = clParseNum(parts[2]); if (parts[1].trim() && num !== null) { name = parts[1].trim(); value = num; } }
            }
          }
          if (value === null) throw new Error(`'${line}' does not end with a number, like Apples, 12.`);
          if (points.length >= 24) throw new Error("Use up to 24 rows so the chart stays readable.");
          points.push({ name, value });
        }
        if (!points.length) throw new Error("Paste at least one row, like Apples, 12.");
        return points;
      };
      const clFmt = (value) => Math.abs(value - Math.round(value)) < 1e-9
        ? Math.round(value).toLocaleString("en-US")
        : value.toLocaleString("en-US", { maximumFractionDigits: 2 });
      const clNice = (value) => {
        if (value <= 0) return 1;
        const step = 10 ** Math.floor(Math.log10(value));
        for (const size of [1, 2, 2.5, 5, 10]) if (size * step >= value) return size * step;
        return 10 * step;
      };
      const clElide = (ctx, text, width) => {
        if (ctx.measureText(text).width <= width) return text;
        let out = text;
        while (out.length > 1 && ctx.measureText(out + "...").width > width) out = out.slice(0, -1);
        return out + "...";
      };
      const clSummary = (points, kind, title) => {
        const total = points.reduce((sum, p) => sum + p.value, 0);
        const avg = total / points.length;
        const biggest = points.reduce((a, b) => (b.value > a.value ? b : a));
        const smallest = points.reduce((a, b) => (b.value < a.value ? b : a));
        const text = `${kind} chart - ${points.length} point${points.length === 1 ? "" : "s"} - total ${clFmt(total)} - average ${clFmt(avg)} - largest ${biggest.name} (${clFmt(biggest.value)}) - smallest ${smallest.name} (${clFmt(smallest.value)})`;
        return title.trim() ? `${title.trim()} - ${text}` : text;
      };
      let clPoints = [], clSummaryText = "";
      const clDraw = () => {
        if (!clCtx || !clCanvas) return;
        const ctx = clCtx, W = clCanvas.width, H = clCanvas.height;
        const kind = clKind.value;
        const title = clTitle.value;
        ctx.clearRect(0, 0, W, H);
        ctx.fillStyle = "#060a1a";
        ctx.fillRect(0, 0, W, H);
        try {
          const points = clParse(clSource.value);
          if (kind === "Pie" && points.some((p) => p.value <= 0)) {
            const bad = points.find((p) => p.value <= 0);
            throw new Error(`Pie charts need numbers above zero, and ${bad.name} is ${clFmt(bad.value)}.`);
          }
          clPoints = points;
          clSummaryText = clSummary(points, kind, title);
          clSaid.classList.remove("bad");
          clSaid.textContent = `${points.length} rows ready. Nothing leaves this tab.`;
          const colors = clPalette(points.length);
          const left = 72, top = title.trim() ? 62 : 26, right = W - 28, bottom = H - 54;
          ctx.textBaseline = "middle";
          if (title.trim()) {
            ctx.fillStyle = "#f2f6ff";
            ctx.font = "700 22px 'Nebula UI', 'Segoe UI', sans-serif";
            ctx.textAlign = "left";
            ctx.fillText(clElide(ctx, title.trim(), W - 48), 24, 30);
          }
          if (kind === "Pie") {
            const parts = points.map((p) => ({ ...p }));
            const total = parts.reduce((sum, p) => sum + p.value, 0);
            const legendW = Math.min(260, (right - left) * 0.42);
            const areaW = right - left - legendW - 18;
            const side = Math.max(80, Math.min(areaW, bottom - top));
            const cx = left + areaW / 2, cy = top + (bottom - top) / 2;
            let angle = -Math.PI / 2;
            parts.forEach((p, i) => {
              const span = (p.value / total) * Math.PI * 2;
              ctx.beginPath();
              ctx.moveTo(cx, cy);
              ctx.arc(cx, cy, side / 2, angle, angle + span);
              ctx.closePath();
              ctx.fillStyle = colors[i % colors.length];
              ctx.fill();
              ctx.strokeStyle = "rgba(6,10,26,.8)";
              ctx.lineWidth = 1.5;
              ctx.stroke();
              angle += span;
            });
            ctx.beginPath();
            ctx.arc(cx, cy, side * 0.21, 0, Math.PI * 2);
            ctx.fillStyle = "#060a1a";
            ctx.fill();
            ctx.font = "12px 'Nebula UI', 'Segoe UI', sans-serif";
            const lx = right - legendW + 4, rowH = Math.min(26, Math.max(17, (bottom - top) / Math.max(1, parts.length)));
            let ly = top + 4;
            parts.slice(0, 10).forEach((p, i) => {
              ctx.fillStyle = colors[i % colors.length];
              ctx.fillRect(lx, ly + 2, 11, 11);
              ctx.fillStyle = "#dce6ff";
              ctx.textAlign = "left";
              const share = ((p.value / total) * 100).toFixed(1);
              ctx.fillText(clElide(ctx, `${p.name}  ${share}%`, legendW - 26), lx + 17, ly + 8);
              ly += rowH;
            });
            if (parts.length > 10) {
              ctx.fillStyle = "#9bb0d8";
              ctx.fillText(`+ ${parts.length - 10} more`, lx + 17, ly + 8);
            }
          } else {
            const values = points.map((p) => p.value);
            let highest = Math.max(0, ...values), lowest = Math.min(0, ...values);
            if (highest === lowest) highest = lowest + 1;
            if (highest > 0) highest = clNice(highest);
            if (lowest < 0) lowest = -clNice(-lowest);
            const plot = { x: left, y: top + 8, w: right - left - 6, h: bottom - top - 16 };
            const yOf = (value) => plot.y + plot.h - ((value - lowest) / (highest - lowest)) * plot.h;
            ctx.font = "11px 'Nebula UI', 'Segoe UI', sans-serif";
            for (let i = 0; i <= 4; i += 1) {
              const value = lowest + ((highest - lowest) * i) / 4;
              const y = yOf(value);
              ctx.strokeStyle = "rgba(255,255,255,.12)";
              ctx.lineWidth = 1;
              ctx.beginPath(); ctx.moveTo(plot.x, y); ctx.lineTo(plot.x + plot.w, y); ctx.stroke();
              ctx.fillStyle = "#a5b4d7";
              ctx.textAlign = "right";
              ctx.fillText(clFmt(value), plot.x - 8, y);
            }
            const zero = yOf(0);
            ctx.strokeStyle = "rgba(255,255,255,.32)";
            ctx.beginPath(); ctx.moveTo(plot.x, zero); ctx.lineTo(plot.x + plot.w, zero); ctx.stroke();
            const slot = plot.w / points.length;
            const showValues = points.length <= 12;
            if (kind === "Bar") {
              const barW = Math.max(6, Math.min(72, slot * 0.62));
              ctx.font = "11px 'Nebula UI', 'Segoe UI', sans-serif";
              points.forEach((p, i) => {
                const cx = plot.x + slot * (i + 0.5);
                const topY = Math.min(yOf(p.value), zero);
                const height = Math.max(2, Math.abs(yOf(p.value) - zero));
                const grad = ctx.createLinearGradient(0, topY, 0, topY + height);
                grad.addColorStop(0, colors[i % colors.length]);
                grad.addColorStop(1, "rgba(6,10,26,.35)");
                ctx.fillStyle = grad;
                const x = cx - barW / 2, r = Math.min(7, barW / 3);
                ctx.beginPath();
                ctx.moveTo(x + r, topY);
                ctx.arcTo(x + barW, topY, x + barW, topY + height, r);
                ctx.lineTo(x + barW, topY + height);
                ctx.lineTo(x, topY + height);
                ctx.lineTo(x, topY + r);
                ctx.arcTo(x, topY, x + barW, topY, r);
                ctx.closePath();
                ctx.fill();
                ctx.fillStyle = "#96a6cc";
                ctx.textAlign = "center";
                ctx.fillText(clElide(ctx, p.name, slot - 4), cx, bottom + 16);
                if (showValues) {
                  ctx.fillStyle = "#dce6ff";
                  ctx.fillText(clFmt(p.value), cx, p.value >= 0 ? topY - 10 : topY + height + 10);
                }
              });
            } else {
              const centers = points.map((p, i) => ({ x: plot.x + slot * (i + 0.5), y: yOf(p.value) }));
              if (centers.length > 1) {
                const fill = ctx.createLinearGradient(0, plot.y, 0, plot.y + plot.h);
                fill.addColorStop(0, "rgba(46,180,255,.28)");
                fill.addColorStop(1, "rgba(46,180,255,0)");
                ctx.beginPath();
                ctx.moveTo(centers[0].x, zero);
                centers.forEach((c) => ctx.lineTo(c.x, c.y));
                ctx.lineTo(centers[centers.length - 1].x, zero);
                ctx.closePath();
                ctx.fillStyle = fill;
                ctx.fill();
                ctx.beginPath();
                centers.forEach((c, i) => (i ? ctx.lineTo(c.x, c.y) : ctx.moveTo(c.x, c.y)));
                ctx.strokeStyle = colors[0];
                ctx.lineWidth = 3;
                ctx.lineJoin = "round";
                ctx.lineCap = "round";
                ctx.stroke();
              }
              centers.forEach((c, i) => {
                ctx.beginPath();
                ctx.arc(c.x, c.y, 5, 0, Math.PI * 2);
                ctx.fillStyle = colors[i % colors.length];
                ctx.fill();
                ctx.strokeStyle = "#060a1a";
                ctx.lineWidth = 2;
                ctx.stroke();
              });
              ctx.font = "11px 'Nebula UI', 'Segoe UI', sans-serif";
              points.forEach((p, i) => {
                ctx.fillStyle = "#96a6cc";
                ctx.textAlign = "center";
                ctx.fillText(clElide(ctx, p.name, slot - 4), centers[i].x, bottom + 16);
                if (showValues) {
                  ctx.fillStyle = "#dce6ff";
                  ctx.fillText(clFmt(p.value), centers[i].x, centers[i].y - 16);
                }
              });
            }
          }
        } catch (error) {
          clPoints = []; clSummaryText = "";
          ctx.fillStyle = "#b4c3e6";
          ctx.font = "15px 'Nebula UI', 'Segoe UI', sans-serif";
          ctx.textAlign = "center";
          ctx.fillText(clElide(ctx, error.message, W - 60), W / 2, H / 2);
          clSaid.classList.add("bad");
          clSaid.textContent = error.message;
        }
      };
      clSource.addEventListener("input", clDraw);
      clKind.addEventListener("change", clDraw);
      clTitle.addEventListener("input", clDraw);
      clDownload.addEventListener("click", () => {
        if (!clPoints.length) { clSaid.classList.add("bad"); clSaid.textContent = "There is no chart to save yet."; return; }
        const link = document.createElement("a");
        link.href = clCanvas.toDataURL("image/png");
        link.download = "chart.png";
        document.body.append(link);
        link.click();
        link.remove();
        clSaid.classList.remove("bad");
        clSaid.textContent = "Saved chart.png.";
      });
      clCopy.addEventListener("click", async () => {
        if (!clSummaryText) { clSaid.classList.add("bad"); clSaid.textContent = "There is no chart to describe yet."; return; }
        const ok = await copy(clSummaryText);
        clSaid.classList.toggle("bad", !ok);
        clSaid.textContent = ok ? "Copied the chart summary." : "Could not copy. Select the summary and copy it by hand.";
      });
      clDraw();
    }
  }

  // ---- Find a demo
  {
    const find = one("#play-find");
    if (find) {
      const count = one("#play-find-count");
      const list = every(".play-tabs [data-play]");
      const filterTabs = () => {
        const query = find.value.trim().toLowerCase();
        let shown = 0;
        list.forEach((tab) => {
          const hit = !query || tab.textContent.toLowerCase().includes(query);
          tab.hidden = !hit;
          if (hit) shown += 1;
        });
        if (count) count.textContent = query ? `${shown} of ${list.length} demos` : `${list.length} demos`;
        const open = list.filter((tab) => !tab.hidden);
        const selected = open.find((tab) => tab.getAttribute("aria-selected") === "true");
        if (open.length && !selected) open[0].click();
      };
      find.addEventListener("input", filterTabs);
      filterTabs();
    }
  }
})();
