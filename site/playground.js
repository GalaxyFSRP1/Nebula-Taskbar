// Playground: tabs for the browser demos, plus Rename files, Checksums, Speed reader and the theme lab.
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
      let next = -1;
      if (event.key === "ArrowRight") next = (i + 1) % tabs.length;
      else if (event.key === "ArrowLeft") next = (i - 1 + tabs.length) % tabs.length;
      else if (event.key === "Home") next = 0;
      else if (event.key === "End") next = tabs.length - 1;
      if (next < 0) return;
      event.preventDefault();
      tabs[next].focus();
      show(tabs[next]);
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
})();
