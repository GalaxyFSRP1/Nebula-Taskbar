// The page works without this. It adds the theme maker, finding an app, looking at pictures, the copy button, how often it was downloaded and a little glow.
(() => {
  const root = document.documentElement;
  const one = (name) => document.querySelector(name);
  const every = (name) => [...document.querySelectorAll(name)];
  const keep = (name, value) => { try { localStorage.setItem(name, value); } catch { /* private window */ } };
  const kept = (name) => { try { return localStorage.getItem(name); } catch { return null; } };
  const copy = async (text) => { try { await navigator.clipboard.writeText(text); return true; } catch { return false; } };
  const script = document.currentScript;
  const base = script && script.src ? script.src.replace(/site\/site\.js(?:\?.*)?$/, "") : "";
  const stamp = script && script.src ? (new URL(script.src, location.href).searchParams.get("v") || "") : "";

  // ---- subdomains are single pages with one Home button back to the main site
  const subdomain = location.hostname.toLowerCase().match(/^(docs|guide|download)\.nebulataskbar\.onyqos\.com$/);
  if (subdomain) {
    document.documentElement.classList.add("subdomain-page");
    const mainHome = "https://nebulataskbar.onyqos.com/";
    const brand = one("header a.name");
    if (brand) brand.href = mainHome;
    const nav = one("header .top");
    if (nav) {
      nav.replaceChildren();
      const link = document.createElement("a");
      link.className = "subdomain-home";
      link.href = mainHome;
      link.textContent = "Home";
      link.title = "Back to NebulaMapper Taskbar";
      nav.append(link);
    }
  }

  // ---- clean addresses on Cloudflare: /docs and /apps, never /docs.html
  const siteHost = location.hostname.toLowerCase();
  const onMain = siteHost === "nebulataskbar.onyqos.com" || siteHost === "www.nebulataskbar.onyqos.com";
  if (onMain || subdomain) {
    every("a[href]").forEach((link) => {
      const raw = link.getAttribute("href") || "";
      const found = /^(?:\.\/|\/)?(index|[a-z0-9-]+)\.html(#[^?]*)?$/i.exec(raw);
      if (!found) return;
      let name = found[1].toLowerCase();
      const hash = found[2] || "";
      if (name === "index") name = "";
      if (subdomain) {
        if (name === subdomain[1]) link.href = hash || "#";
        else link.href = (name ? `https://nebulataskbar.onyqos.com/${name}` : "https://nebulataskbar.onyqos.com/") + hash;
      } else {
        link.href = (name ? `/${name}` : "/") + hash;
      }
    });
    if (onMain) {
      const current = (location.pathname.replace(/\/+$/, "").replace(/\.html$/i, "").replace(/^\//, "") || "index").toLowerCase();
      every("header .top a, footer .foot a").forEach((link) => {
        if (!link.href || !link.href.startsWith(location.origin)) return;
        const page = new URL(link.href).pathname.replace(/\.html$/i, "").replace(/\/+$/, "").replace(/^\//, "") || "index";
        if (page === current) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
      });
    }
  }

  // ---- colors
  const themes = every(".themes button");
  const wells = every(".wells input");
  let colors = ["#2eb4ff", "#8a5ae0", "#ff2a55"];
  const code = () => colors.map((color) => color.slice(1).toUpperCase()).join("-");
  const lum = (hex) => {
    const parts = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2];
  };
  const contrast = (a, b) => {
    const x = lum(a), y = lum(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  };
  const drawContrast = () => {
    const box = one("#contrast");
    if (!box) return;
    box.replaceChildren();
    ["Start", "Middle", "End"].forEach((name, i) => {
      const value = contrast(colors[i], "#04060f");
      const row = document.createElement("div");
      const swatch = document.createElement("i");
      swatch.style.background = colors[i];
      const label = document.createElement("span");
      label.textContent = name;
      const num = document.createElement("b");
      num.textContent = `${value.toFixed(1)} : 1`;
      const badge = document.createElement("em");
      badge.textContent = value >= 7 ? "AAA" : value >= 4.5 ? "AA" : value >= 3 ? "AA large" : "Low";
      row.append(swatch, label, num, badge);
      box.append(row);
    });
  };
  const paint = (next, save = true) => {
    colors = next.map((color) => color.toLowerCase());
    ["--a", "--b", "--c"].forEach((name, i) => root.style.setProperty(name, colors[i]));
    wells.forEach((well, i) => { well.value = colors[i]; });
    themes.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.colors.toLowerCase() === colors.join(" "))));
    if (one("#use")) one("#use").href = `nebula:theme%20${code()}`;
    drawContrast();
    if (save) keep("theme", colors.join(" "));
  };
  themes.forEach((button) => button.addEventListener("click", () => paint(button.dataset.colors.split(" "))));

  const linked = () => /^#theme=([0-9a-f]{6})-?([0-9a-f]{6})-?([0-9a-f]{6})$/i.exec(location.hash);
  const follow = () => {
    const found = linked();
    if (!found) return false;
    paint(found.slice(1).map((color) => `#${color}`));
    const place = one("#maker") || one("#themes");
    if (place) place.scrollIntoView({ block: "center" });
    return true;
  };

  const hsl = (h, s, l) => {
    const part = (n) => {
      const k = (n + h * 12) % 12;
      const value = l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1));
      return Math.round(value * 255).toString(16).padStart(2, "0");
    };
    return `#${part(0)}${part(8)}${part(4)}`;
  };
  // The three strongest colors of a picture that are not almost the same. Null for a gray one
  const read = (picture) => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 80;
    const pen = canvas.getContext("2d");
    pen.drawImage(picture, 0, 0, 80, 80);
    const data = pen.getImageData(0, 0, 80, 80).data;
    const boxes = Array.from({ length: 24 }, () => ({ much: 0, s: 0, l: 0 }));
    for (let i = 0; i < data.length; i += 4) {
      const [r, g, b] = [data[i] / 255, data[i + 1] / 255, data[i + 2] / 255];
      const high = Math.max(r, g, b), low = Math.min(r, g, b), far = high - low;
      if (far < 0.1 || data[i + 3] < 128) continue;
      const h = (high === r ? (g - b) / far + 6 : high === g ? (b - r) / far + 2 : (r - g) / far + 4) / 6 % 1;
      const l = (high + low) / 2, box = boxes[Math.floor(h * 24) % 24];
      box.much += far; box.s += far * (far / (1 - Math.abs(2 * l - 1) || 1)); box.l += far * l;
    }
    const order = boxes.map((box, i) => ({ ...box, i })).filter((box) => box.much > 6).sort((x, y) => y.much - x.much);
    if (!order.length) return null;
    const picked = [];
    for (const box of order) {
      if (picked.every((other) => Math.min(Math.abs(other.i - box.i), 24 - Math.abs(other.i - box.i)) > 1)) picked.push(box);
      if (picked.length === 3) break;
    }
    while (picked.length < 3) picked.push({ ...picked[picked.length - 1], i: (picked[picked.length - 1].i + 2) % 24 });
    return picked.map((box) => hsl((box.i + 0.5) / 24, Math.min(1, Math.max(0.55, box.s / box.much)), Math.min(0.68, Math.max(0.52, box.l / box.much))));
  };

  const maker = one("#maker");
  if (maker) {
    maker.hidden = false;
    const said = one("#said");
    const file = one("#file");
    wells.forEach((well) => well.addEventListener("input", () => paint(wells.map((other) => other.value))));
    one("#dice").addEventListener("click", () => {
      const start = Math.random(), step = (Math.random() < 0.5 ? -1 : 1) * (0.09 + Math.random() * 0.11);
      paint([0, 1, 2].map((i) => hsl((start + step * i + 1) % 1, 0.92, 0.6)));
    });
    const take = async (picture) => {
      if (!picture) return;
      try {
        const found = read(await createImageBitmap(picture));
        if (found) paint(found);
        said.textContent = found ? "These are the colors of your picture." : "That picture has no colors to use.";
      } catch { said.textContent = "Your browser can't read that picture. Try a JPG or PNG."; }
    };
    one("#photo").addEventListener("click", () => file.click());
    file.addEventListener("change", () => { take(file.files[0]); file.value = ""; });
    maker.addEventListener("dragover", (event) => event.preventDefault());
    maker.addEventListener("drop", (event) => { event.preventDefault(); take(event.dataTransfer.files[0]); });
    one("#use").addEventListener("click", () => { said.textContent = "Your browser asks if it may open NebulaMapper. If nothing happens, it is not installed on this PC."; });
    one("#share").addEventListener("click", async () => {
      const link = `${location.origin}${location.pathname}#theme=${code().toLowerCase()}`;
      said.textContent = (await copy(link)) ? "Copied. Whoever opens it sees these colors." : link;
    });
    const copyCode = one("#code");
    if (copyCode) copyCode.addEventListener("click", async () => {
      const text = `Nebula:${code()}`;
      said.textContent = (await copy(text)) ? "Copied the app code. Paste it into the search on the bar with 'do code', or send it to a friend." : text;
    });
    const copyCss = one("#css-copy");
    if (copyCss) copyCss.addEventListener("click", async () => {
      const text = `:root {\n  --a: ${colors[0]};\n  --b: ${colors[1]};\n  --c: ${colors[2]};\n}`;
      said.textContent = (await copy(text)) ? "Copied the CSS variables for your own page." : text;
    });
    const lucky = one("#lucky");
    if (lucky) lucky.addEventListener("click", () => {
      if (!themes.length) return;
      const pick = themes[Math.floor(Math.random() * themes.length)];
      paint(pick.dataset.colors.split(" "));
      said.textContent = `Tried ${pick.textContent.trim()} from the ready-made themes.`;
    });

    // Kept colors, so a palette can be tried again later without a link
    const keepKey = "nebulaKeptColors";
    const keepButton = one("#keep");
    const forgetButton = one("#forget");
    const shelf = one("#saved");
    const isTriple = (value) => Array.isArray(value) && value.length === 3 && value.every((color) => /^#[0-9a-f]{6}$/i.test(color));
    const readKept = () => {
      try {
        const list = JSON.parse(kept(keepKey) || "[]");
        return Array.isArray(list) ? list.filter(isTriple).slice(0, 12) : [];
      } catch { return []; }
    };
    let keptList = readKept();
    const drawKept = () => {
      if (!shelf || !forgetButton || !keepButton) return;
      shelf.replaceChildren();
      keptList.forEach((triple) => {
        const swatch = document.createElement("button");
        swatch.type = "button";
        swatch.title = triple.map((c) => c.toUpperCase()).join(" ");
        swatch.setAttribute("aria-label", `Use kept colors ${triple.map((c) => c.toUpperCase()).join(" ")}`);
        swatch.style.background = `linear-gradient(90deg, ${triple[0]}, ${triple[1]}, ${triple[2]})`;
        swatch.addEventListener("click", () => paint(triple));
        shelf.append(swatch);
      });
      shelf.hidden = !keptList.length;
      forgetButton.hidden = !keptList.length;
    };
    const saveKept = (list) => {
      keptList = list.slice(0, 12);
      keep(keepKey, JSON.stringify(keptList));
      drawKept();
    };
    if (keepButton && forgetButton && shelf) {
      keepButton.addEventListener("click", () => {
        const next = colors.map((c) => c.toLowerCase());
        if (!keptList.some((triple) => triple.join(" ") === next.join(" "))) {
          saveKept([next, ...keptList]);
          said.textContent = "Kept. Click its swatch to try it again, or share it as a link.";
        } else {
          said.textContent = "Those colors are already kept below.";
        }
      });
      forgetButton.addEventListener("click", () => {
        saveKept([]);
        said.textContent = "Kept colors cleared.";
      });
      drawKept();
    }
  }
  const before = (kept("theme") || "").trim();
  if (!follow() && /^(#[0-9a-f]{6} ?){3}$/i.test(before)) paint(before.split(" "));
  drawContrast();
  addEventListener("hashchange", follow);

  // ---- finding a theme by name on the themes page
  const themeFind = one("#theme-find");
  if (themeFind) {
    const buttons = every(".themes button");
    themeFind.parentElement.hidden = false;
    themeFind.addEventListener("input", () => {
      const words = themeFind.value.toLowerCase().split(/\s+/).filter(Boolean);
      let many = 0;
      buttons.forEach((button) => {
        button.hidden = !words.every((word) => button.textContent.toLowerCase().includes(word));
        many += !button.hidden;
      });
      themeFind.nextElementSibling.textContent = words.length ? (many ? `${many} found` : "No theme with that name") : "";
    });
  }

  // ---- trying Pick one right on the apps page
  const pickGo = one("#pick-go");
  if (pickGo) {
    const box = one("#pick-options");
    const out = one("#pick-out");
    const clear = one("#pick-clear");
    const choose = () => {
      const items = box.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
      if (!items.length) {
        out.textContent = "Add a few choices first, one on each line.";
        return;
      }
      out.textContent = items[Math.floor(Math.random() * items.length)];
    };
    pickGo.addEventListener("click", choose);
    box.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") { event.preventDefault(); choose(); }
    });
    if (clear) clear.addEventListener("click", () => { box.value = ""; out.textContent = "Ready when you are."; box.focus(); });
  }

  // ---- finding an app, filtering by group, and opening a random guide
  const find = one("#find");
  if (find) {
    const apps = every(".apps li");
    const filters = every("#group-filter button");
    const lists = every(".apps");
    let group = "all";
    const apply = () => {
      const words = find.value.toLowerCase().split(/\s+/).filter(Boolean);
      let many = 0;
      apps.forEach((app) => {
        const list = app.closest(".apps");
        const heading = list ? list.previousElementSibling : null;
        const inGroup = group === "all" || (heading && heading.id === group);
        app.hidden = !inGroup || !words.every((word) => app.textContent.toLowerCase().includes(word));
        many += !app.hidden;
      });
      lists.forEach((list) => {
        const none = ![...list.children].some((app) => !app.hidden);
        list.hidden = none;
        if (list.previousElementSibling) list.previousElementSibling.hidden = none;
      });
      const narrowed = words.length > 0 || group !== "all";
      find.nextElementSibling.textContent = narrowed ? (many ? `${many} found` : "Nothing with that name") : "";
    };
    find.parentElement.hidden = false;
    find.addEventListener("input", apply);
    filters.forEach((button) => button.addEventListener("click", () => {
      group = button.dataset.group;
      filters.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
      apply();
    }));
    const random = one("#random-app");
    if (random) random.addEventListener("click", () => {
      const guides = apps.filter((app) => !app.hidden).map((app) => app.querySelector('a[href^="guide.html#app-"]')).filter(Boolean);
      if (!guides.length) {
        find.nextElementSibling.textContent = "Nothing to open. Try another search or group.";
        return;
      }
      location.href = guides[Math.floor(Math.random() * guides.length)].getAttribute("href");
    });
  }

  // ---- trying Units right on the apps page
  const unitKind = one("#unit-kind");
  if (unitKind) {
    const UNIT_TABLE = {
      Length: { Meter: 1, Kilometer: 1000, Centimeter: 0.01, Millimeter: 0.001, Inch: 0.0254, Foot: 0.3048, Yard: 0.9144, Mile: 1609.344 },
      Weight: { Kilogram: 1, Gram: 0.001, Milligram: 0.000001, Pound: 0.45359237, Ounce: 0.028349523125, Stone: 6.35029318, Tonne: 1000 },
      Temperature: { Celsius: 1, Fahrenheit: 1, Kelvin: 1 },
      Data: { Byte: 1, Kilobyte: 1000, Megabyte: 1e6, Gigabyte: 1e9, Terabyte: 1e12, Kibibyte: 1024, Mebibyte: 1048576, Gibibyte: 1073741824 },
      Time: { Second: 1, Minute: 60, Hour: 3600, Day: 86400, Week: 604800 },
      Area: { "Square meter": 1, "Square kilometer": 1e6, Hectare: 10000, "Square foot": 0.09290304, "Square mile": 2589988.110336, Acre: 4046.8564224 },
      Volume: { Liter: 1, Milliliter: 0.001, "Cubic meter": 1000, "Gallon (US)": 3.785411784, "Cup (US)": 0.2365882365, "Fluid ounce (US)": 0.0295735295625 },
      Speed: { "Kilometer per hour": 0.2777777777777778, "Mile per hour": 0.44704, "Meter per second": 1, Knot: 0.5144444444444445 },
    };
    const UNIT_DEFAULTS = {
      Length: ["Meter", "Foot"], Weight: ["Kilogram", "Pound"], Temperature: ["Celsius", "Fahrenheit"],
      Data: ["Megabyte", "Mebibyte"], Time: ["Hour", "Minute"], Area: ["Square meter", "Square foot"],
      Volume: ["Liter", "Gallon (US)"], Speed: ["Kilometer per hour", "Mile per hour"],
    };
    const unitAmount = one("#unit-amount");
    const unitFrom = one("#unit-from");
    const unitTo = one("#unit-to");
    const unitOut = one("#unit-out");
    const unitNote = one("#unit-note");
    const unitCopy = one("#unit-copy");
    const unitSwap = one("#unit-swap");
    let lastRaw = "";
    const unitValue = () => {
      const text = unitAmount.value.trim();
      if (!text) return null;
      const value = Number(text);
      return Number.isFinite(value) ? value : null;
    };
    const unitConvert = (kind, value, from, to) => {
      if (kind === "Temperature") {
        const kelvin = from === "Celsius" ? value + 273.15 : from === "Fahrenheit" ? (value - 32) * 5 / 9 + 273.15 : value;
        return to === "Celsius" ? kelvin - 273.15 : to === "Fahrenheit" ? (kelvin - 273.15) * 9 / 5 + 32 : kelvin;
      }
      const table = UNIT_TABLE[kind];
      return value * table[from] / table[to];
    };
    const unitShow = (value) => {
      if (!Number.isFinite(value)) return "—";
      if (value === 0) return "0";
      const size = Math.abs(value);
      if (size >= 1e15 || size < 0.000001) return value.toExponential(6).replace(/\.?0+e/, "e");
      return value.toLocaleString("en-US", { maximumFractionDigits: 8 });
    };
    const fillUnits = (kind, preferFrom, preferTo) => {
      const names = Object.keys(UNIT_TABLE[kind]);
      const defaults = UNIT_DEFAULTS[kind] || [];
      const from = names.includes(preferFrom) ? preferFrom : (names.includes(defaults[0]) ? defaults[0] : names[0]);
      const to = names.includes(preferTo) && preferTo !== from ? preferTo : (names.includes(defaults[1]) && defaults[1] !== from ? defaults[1] : (names.find((name) => name !== from) || names[0]));
      unitFrom.replaceChildren(...names.map((name) => new Option(name, name)));
      unitTo.replaceChildren(...names.map((name) => new Option(name, name)));
      unitFrom.value = from;
      unitTo.value = to;
    };
    const drawUnits = () => {
      const kind = unitKind.value, from = unitFrom.value, to = unitTo.value, value = unitValue();
      if (value === null) {
        unitOut.textContent = "—";
        unitNote.textContent = unitAmount.value.trim() ? "Type a number, like 12 or 3.5." : "Type an amount above.";
        lastRaw = "";
        return;
      }
      const answer = unitConvert(kind, value, from, to);
      if (!Number.isFinite(answer)) {
        unitOut.textContent = "—";
        unitNote.textContent = "Those units could not be changed.";
        lastRaw = "";
        return;
      }
      const shown = unitShow(answer);
      unitOut.textContent = `${unitShow(value)} ${from} = ${shown} ${to}`;
      unitNote.textContent = "Copy the number, or swap the units to go back the other way.";
      lastRaw = Number(answer.toPrecision(10)).toString();
    };
    unitKind.addEventListener("change", () => { fillUnits(unitKind.value); drawUnits(); });
    unitFrom.addEventListener("change", drawUnits);
    unitTo.addEventListener("change", drawUnits);
    unitAmount.addEventListener("input", drawUnits);
    unitSwap.addEventListener("click", () => {
      const at = unitFrom.value;
      unitFrom.value = unitTo.value;
      unitTo.value = at;
      drawUnits();
    });
    if (unitCopy) unitCopy.addEventListener("click", async () => {
      if (!lastRaw) {
        unitNote.textContent = "Nothing to copy yet.";
        return;
      }
      unitNote.textContent = (await copy(lastRaw)) ? "Copied the result." : lastRaw;
    });
    fillUnits("Length");
    drawUnits();
  }

  // ---- the tour: one thing at a time
  const tour = one(".tour");
  if (tour) {
    const parts = [...tour.querySelectorAll("article")];
    const list = document.createElement("div");
    list.className = "topics";
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-label", "What you get");
    const pick = (index, focus) => parts.forEach((part, i) => {
      const on = i === (index + parts.length) % parts.length;
      part.hidden = !on;
      list.children[i].setAttribute("aria-selected", on);
      list.children[i].tabIndex = on ? 0 : -1;
      if (on && focus) list.children[i].focus();
    });
    parts.forEach((part, i) => {
      const button = document.createElement("button");
      button.type = "button";
      button.id = `${part.id}-tab`;
      button.textContent = part.dataset.name;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-controls", part.id);
      part.setAttribute("role", "tabpanel");
      part.setAttribute("aria-labelledby", button.id);
      button.addEventListener("click", () => pick(i));
      button.addEventListener("keydown", (event) => {
        const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
        if (step) { event.preventDefault(); pick(i + step, true); }
      });
      list.append(button);
    });
    tour.prepend(list);
    tour.classList.add("on");
    pick(0);
    // The other pictures come when the tour is near, so that a click shows them at once
    if ("IntersectionObserver" in window) new IntersectionObserver((seen, watch) => {
      if (!seen.some((entry) => entry.isIntersecting)) return;
      watch.disconnect();
      parts.forEach((part) => { new Image().src = part.querySelector("img").src; });
    }, { rootMargin: "300px" }).observe(tour);
    else parts.forEach((part) => { new Image().src = part.querySelector("img").src; });
  }

  // ---- the guide and the changes: finding something, and where you are
  const seek = one(".seek input");
  if (seek) {
    const parts = every(".part");
    const said = seek.nextElementSibling;
    const links = new Map(every(".guide nav a").map((link) => [link.hash.slice(1), link]));
    const first = parts.map((part) => part.open);
    seek.parentElement.hidden = false;
    seek.addEventListener("input", () => {
      const plain = (text) => text.toLowerCase().replace(/[-'’]/g, "");
      const words = plain(seek.value).split(/\s+/).filter(Boolean);
      let many = 0;
      parts.forEach((part, i) => {
        const title = plain(part.querySelector("h2").textContent);
        const all = words.every((word) => title.includes(word));
        let here = 0;
        part.querySelectorAll("li, dl > div, p, pre").forEach((row) => {
          // The words over a list count for every line in it
          const over = row.parentElement.previousElementSibling;
          const text = plain(row.textContent + (over && over.tagName === "H3" ? ` ${over.textContent}` : ""));
          row.hidden = !all && !words.every((word) => text.includes(word));
          here += !row.hidden;
        });
        part.querySelectorAll("ul, dl").forEach((list) => {
          list.hidden = ![...list.children].some((row) => !row.hidden);
          if (list.previousElementSibling && list.previousElementSibling.tagName === "H3") list.previousElementSibling.hidden = list.hidden;
        });
        part.hidden = !here;
        if (part.tagName === "DETAILS") part.open = words.length ? true : first[i];
        const link = links.get(part.id);
        if (link) link.hidden = !here;
        many += here;
      });
      said.textContent = words.length ? (many ? `${many} found` : "Nothing found. Try another word") : "";
      if (words.length) scrollTo({ top: Math.min(scrollY, seek.closest(".guide").offsetTop - 90), behavior: "instant" });
    });
    // A link to an older version opens it
    const open = () => {
      if (location.hash.length < 2) return;
      let id;
      try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
      const to = document.getElementById(id);
      if (to && to.tagName === "DETAILS") { to.open = true; to.scrollIntoView({ behavior: "instant" }); }
    };
    addEventListener("hashchange", open);
    every(".versions nav a").forEach((link) => link.addEventListener("click", () => setTimeout(open)));
    open();
    if ("IntersectionObserver" in window) {
      const watch = new IntersectionObserver(() => {
        const now = parts.filter((part) => !part.hidden && part.getBoundingClientRect().top < 140).pop();
        links.forEach((link, id) => { if (now && id === now.id) link.setAttribute("aria-current", "true"); else link.removeAttribute("aria-current"); });
      }, { rootMargin: "-130px 0px -60% 0px", threshold: [0, 0.01, 0.1, 0.5, 1] });
      parts.forEach((part) => watch.observe(part));
    }
  }

  // ---- copy a direct link to any guide chapter
  every(".chapter-copy").forEach((button) => {
    const label = button.textContent;
    button.addEventListener("click", async () => {
      const target = button.dataset.target || "";
      const address = `${location.origin}${location.pathname}#${target}`;
      let ok = false;
      try { await navigator.clipboard.writeText(address); ok = true; } catch { ok = false; }
      button.textContent = ok ? "Copied" : "Copy failed";
      setTimeout(() => { button.textContent = label; }, 1600);
    });
  });

  // ---- mark guide chapters as read, remember it on this PC, and print
  const readButtons = every(".chapter-read");
  if (readButtons.length) {
    const key = "nebula-guide-read";
    let marked = new Set();
    try {
      const raw = JSON.parse(localStorage.getItem(key) || "[]");
      if (Array.isArray(raw)) marked = new Set(raw.filter((item) => typeof item === "string"));
    } catch { marked = new Set(); }
    const fill = one("#guide-read-fill"), said = one("#guide-progress"), reset = one("#guide-reset"), readAll = one("#guide-read-all");
    const links = new Map(every(".guide nav a[href^='#']").map((link) => [link.hash.slice(1), link]));
    const save = () => { try { localStorage.setItem(key, JSON.stringify([...marked])); } catch { /* private mode */ } };
    const sync = () => {
      readButtons.forEach((button) => {
        const id = button.dataset.target || "";
        const on = marked.has(id);
        button.setAttribute("aria-pressed", String(on));
        button.textContent = on ? "Read" : "Mark read";
        const chapter = button.closest(".part");
        if (chapter) chapter.classList.toggle("is-read", on);
        const link = links.get(id);
        if (link) link.classList.toggle("is-read", on);
      });
      const total = readButtons.length;
      const done = readButtons.filter((button) => marked.has(button.dataset.target || "")).length;
      if (fill) fill.style.width = `${total ? Math.round(done * 100 / total) : 0}%`;
      if (said) said.textContent = `${done} of ${total} chapters read`;
      if (reset) reset.hidden = !done;
      if (readAll) readAll.hidden = done === total;
    };
    readButtons.forEach((button) => button.addEventListener("click", () => {
      const id = button.dataset.target || "";
      if (marked.has(id)) marked.delete(id); else marked.add(id);
      save();
      sync();
    }));
    if (reset) reset.addEventListener("click", () => { marked.clear(); save(); sync(); });
    if (readAll) readAll.addEventListener("click", () => { readButtons.forEach((button) => marked.add(button.dataset.target || "")); save(); sync(); });
    const print = one("#guide-print");
    if (print) print.addEventListener("click", () => window.print());
    sync();
  }

  // ---- open or close every version on the changes page
  const versions = one(".versions");
  if (versions) {
    const boxes = every(".versions details.part");
    const nav = versions.querySelector("nav");
    if (boxes.length && nav) {
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "versions-toggle";
      const shown = () => boxes.filter((box) => !box.hidden);
      const check = () => {
        const all = shown();
        toggle.textContent = all.length && all.every((box) => box.open) ? "Close all versions" : "Open all versions";
      };
      toggle.addEventListener("click", () => {
        const all = shown();
        const openAll = all.some((box) => !box.open);
        all.forEach((box) => { box.open = openAll; });
        check();
      });
      nav.append(toggle);
      boxes.forEach((box) => box.addEventListener("toggle", check));
      check();
    }
  }

  // ---- pictures, in a viewer on the page
  const viewer = one(".viewer");
  const pictures = every(".shot, .pics a");
  const viewerImage = viewer && viewer.querySelector("img");
  const viewerCount = viewer && viewer.querySelector("p");
  if (viewer && viewer.showModal && viewerImage && viewerCount && pictures.length) {
    const image = viewerImage, count = viewerCount;
    image.decoding = "async";
    let at = 0;
    const show = (index) => {
      at = (index + pictures.length) % pictures.length;
      const small = pictures[at].querySelector("img");
      image.src = pictures[at].href;
      image.alt = small ? small.alt : "";
      count.textContent = `${at + 1} of ${pictures.length}`;
    };
    pictures.forEach((link, i) => link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      show(i);
      viewer.showModal();
      const first = viewer.querySelector("button");
      if (first) first.focus();
    }));
    viewer.addEventListener("click", (event) => {
      const step = event.target.dataset ? event.target.dataset.step : "";
      if (step === "0" || event.target === viewer) viewer.close();
      else if (step) show(at + Number(step));
    });
    viewer.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft") show(at - 1);
      else if (event.key === "ArrowRight") show(at + 1);
      else if (event.key === "Home") show(0);
      else if (event.key === "End") show(pictures.length - 1);
    });
    // Blank the big picture when the viewer closes so it is not kept in memory
    viewer.addEventListener("close", () => { image.removeAttribute("src"); });
  }

  // ---- buttons
  every(".copy").forEach((button) => button.addEventListener("click", async () => {
    const text = button.parentElement.querySelector("pre");
    if (!text) return;
    if (await copy(text.textContent.trim())) button.textContent = "Copied";
    else {
      button.textContent = "Press Ctrl+C";
      const range = document.createRange();
      range.selectNodeContents(text);
      const pick = getSelection();
      if (pick) { pick.removeAllRanges(); pick.addRange(range); }
    }
    setTimeout(() => { button.textContent = "Copy"; }, 2500);
  }));

  const [windows, linux] = every(".go [data-for]");
  const phone = /Android|iPhone|iPad/.test(navigator.userAgent);
  if (windows && linux && phone && navigator.share) {
    // A phone can't install it, but it can send the page to a PC
    const send = document.createElement("a");
    send.href = "#main";
    send.className = "main";
    send.textContent = "Send this page to my PC";
    send.addEventListener("click", (event) => { event.preventDefault(); navigator.share({ title: document.title, url: location.href.split("#")[0] }).catch(() => {}); });
    windows.classList.remove("main");
    windows.before(send);
  } else if (windows && linux && !phone && /Linux/.test(navigator.userAgent)) {
    // On Linux the other button is the one you want
    windows.classList.remove("main");
    linux.classList.add("main");
    linux.after(windows);
  }
  if (phone && one("#use")) { one("#use").hidden = true; one("#said").textContent = "Send yourself the link and open it on your PC to use these colors there."; }

  const facts = one("[data-repo]");
  if (facts && location.protocol === "https:") {
    fetch(`https://api.github.com/repos/${facts.dataset.repo}/releases?per_page=100`).then((answer) => (answer.ok ? answer.json() : [])).then((all) => {
      if (!all.length) return;
      const many = all.reduce((sum, release) => sum + release.assets.reduce((n, file) => n + file.download_count, 0), 0);
      const day = new Date(all[0].published_at).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
      facts.textContent += `, from ${day}` + (many >= 10 ? `. Downloaded ${many.toLocaleString()} times` : "");
    }).catch(() => {});
  }

  // ---- a little life: things rise in as you scroll, and a soft glow follows the mouse
  const calm = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const rise = every(".rise");
  if (rise.length) {
    if (calm || !("IntersectionObserver" in window)) rise.forEach((item) => item.classList.add("seen"));
    else {
      root.classList.add("reveal");
      const watcher = new IntersectionObserver((entries, watch) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("seen");
          watch.unobserve(entry.target);
        });
      }, { rootMargin: "0px 0px -6% 0px", threshold: 0.04 });
      rise.forEach((item) => watcher.observe(item));
    }
  }
  // ---- numbers in the stat strips count up once, the first time they are seen
  every(".stats b").forEach((stat) => {
    const target = Number(stat.textContent.trim());
    if (!Number.isFinite(target) || target < 10 || calm || !("IntersectionObserver" in window)) return;
    let started = false;
    const finish = () => { stat.textContent = String(target); };
    const watch = new IntersectionObserver((entries) => {
      if (started || !entries.some((entry) => entry.isIntersecting)) return;
      started = true;
      watch.disconnect();
      const begin = performance.now();
      const step = (now) => {
        const part = Math.min(1, (now - begin) / 800);
        stat.textContent = String(Math.round(target * (1 - Math.pow(1 - part, 3))));
        if (part < 1) requestAnimationFrame(step); else finish();
      };
      stat.textContent = "0";
      requestAnimationFrame(step);
    }, { threshold: 0.3 });
    watch.observe(stat);
  });
  const motion = window.matchMedia ? matchMedia("(prefers-reduced-motion: reduce)") : null;
  const fine = !!(window.matchMedia && matchMedia("(pointer: fine)").matches);
  const lively = () => fine && !(motion && motion.matches);
  if (lively()) {
    every(".shot, .two > div, .pics a, .walls a").forEach((card) => {
      // At most one measurement per frame, only after a real pointer move, and clamped to the card
      let waiting = 0, at = null;
      const draw = () => {
        waiting = 0;
        const spot = at;
        at = null;
        if (!spot || !lively()) return;
        const box = card.getBoundingClientRect();
        if (!box.width || !box.height) return;
        card.style.setProperty("--mx", `${Math.max(0, Math.min(100, ((spot.x - box.left) / box.width) * 100)).toFixed(1)}%`);
        card.style.setProperty("--my", `${Math.max(0, Math.min(100, ((spot.y - box.top) / box.height) * 100)).toFixed(1)}%`);
      };
      card.addEventListener("pointermove", (event) => {
        if (event.pointerType === "touch" || !lively()) return;
        at = { x: event.clientX, y: event.clientY };
        if (!waiting) waiting = requestAnimationFrame(draw);
      }, { passive: true });
      card.addEventListener("pointerleave", () => { at = null; }, { passive: true });
    });
  }

  // ---- finding anything on the site: apps, themes, guide pages and versions (Ctrl+K or /)
  const top = one("header .top");
  if (top) {
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "top-find";
    trigger.textContent = "Find";
    trigger.title = "Find on this site (Ctrl+K)";
    trigger.setAttribute("aria-label", "Find on this site");
    const github = top.querySelector('a[href*="github.com"]');
    if (github) top.insertBefore(trigger, github); else if (!subdomain) top.append(trigger);
    const finder = document.createElement("dialog");
    finder.className = "finder";
    finder.setAttribute("aria-label", "Find on this site");
    const box = document.createElement("div");
    box.className = "finder-box";
    const input = document.createElement("input");
    input.type = "search";
    input.id = "sitefind";
    input.placeholder = "Find apps, themes, guide pages, versions...";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "Find on this site");
    input.setAttribute("aria-controls", "sitefind-list");
    const said = document.createElement("p");
    said.className = "small finder-said";
    said.setAttribute("role", "status");
    const kinds = document.createElement("div");
    kinds.className = "finder-kinds";
    kinds.setAttribute("role", "group");
    kinds.setAttribute("aria-label", "Show only one kind");
    let kind = "All";
    ["All", "Page", "App", "Theme", "Guide", "Version"].forEach((name) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.kind = name;
      button.textContent = name === "All" ? "All" : `${name}s`;
      button.setAttribute("aria-pressed", String(name === "All"));
      button.addEventListener("click", () => {
        kind = name;
        [...kinds.children].forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
        draw();
        input.focus();
      });
      kinds.append(button);
    });
    const list = document.createElement("ul");
    list.className = "finder-list";
    list.id = "sitefind-list";
    const tip = document.createElement("p");
    tip.className = "small finder-keys";
    tip.textContent = "Enter opens · Up and Down choose · Esc closes · ? shortcuts";
    box.append(input, kinds, said, list, tip);
    finder.append(box);
    document.body.append(finder);
    let data = null, loading = null, shown = [], at = 0;
    const loadData = () => {
      if (window.NEBULA_FIND) return Promise.resolve(window.NEBULA_FIND);
      if (!loading) loading = new Promise((resolve, reject) => {
        const tag = document.createElement("script");
        tag.src = `${base}site/find.js${stamp ? `?v=${encodeURIComponent(stamp)}` : ""}`;
        tag.onload = () => resolve(window.NEBULA_FIND || []);
        tag.onerror = () => { loading = null; reject(new Error("no index")); };
        document.head.append(tag);
      });
      return loading;
    };
    const choose = (url) => { finder.close(); location.href = url; };
    const mark = () => {
      [...list.children].forEach((item, i) => {
        const btn = item.querySelector("button");
        if (!btn) return;
        btn.setAttribute("aria-selected", String(i === at));
        if (i === at) {
          btn.scrollIntoView({ block: "nearest" });
          input.setAttribute("aria-activedescendant", btn.id);
        }
      });
    };
    const draw = () => {
      const plain = input.value.toLowerCase().trim();
      const words = plain.split(/\s+/).filter(Boolean);
      list.replaceChildren();
      at = 0;
      if (!data || !words.length) {
        said.textContent = data ? "Type a word to find an app, a theme, a guide page or a version." : "Loading the list...";
        shown = [];
        return;
      }
      const score = (item) => {
        const title = item.t.toLowerCase();
        const all = `${title} ${item.d.toLowerCase()} ${item.k.toLowerCase()}`;
        if (!words.every((word) => all.includes(word))) return 0;
        let value = 1;
        if (title === plain) value += 12;
        else if (title.startsWith(plain)) value += 8;
        else if (title.includes(plain)) value += 4;
        if (words.every((word) => title.includes(word))) value += 2;
        return value;
      };
      const pool = data.filter((item) => kind === "All" || item.k === kind);
      shown = pool.map((item) => ({ item, score: score(item) })).filter((x) => x.score > 0)
        .sort((a, b) => b.score - a.score || a.item.t.localeCompare(b.item.t))
        .slice(0, 14).map((x) => x.item);
      if (!shown.length) {
        said.textContent = kind === "All" ? "Nothing found. Try another word." : `Nothing found in ${kind}s. Try All or another word.`;
        return;
      }
      said.textContent = `${shown.length} found`;
      shown.forEach((item, i) => {
        const li = document.createElement("li");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.dataset.url = item.u;
        btn.id = `sitefind-${i}`;
        const kind = document.createElement("span");
        kind.className = "finder-kind";
        kind.textContent = item.k;
        const title = document.createElement("b");
        title.textContent = item.t;
        const small = document.createElement("small");
        small.textContent = item.d;
        btn.append(kind, title, small);
        li.append(btn);
        list.append(li);
      });
      mark();
    };
    const show = () => {
      if (finder.open) { input.focus(); input.select(); return; }
      if (typeof finder.showModal === "function") finder.showModal(); else finder.setAttribute("open", "");
      input.focus();
      draw();
      if (data) return;
      loadData().then((loaded) => { data = loaded; draw(); })
        .catch(() => { said.textContent = "The find list could not load. Try again in a moment."; });
    };
    trigger.addEventListener("click", show);
    input.addEventListener("input", draw);
    list.addEventListener("click", (event) => {
      const btn = event.target.closest ? event.target.closest("button[data-url]") : null;
      if (btn) choose(btn.dataset.url);
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") { event.preventDefault(); if (shown.length) { at = (at + 1) % shown.length; mark(); } }
      else if (event.key === "ArrowUp") { event.preventDefault(); if (shown.length) { at = (at - 1 + shown.length) % shown.length; mark(); } }
      else if (event.key === "Enter") { event.preventDefault(); if (shown[at]) choose(shown[at].u); }
    });
    finder.addEventListener("click", (event) => { if (event.target === finder) finder.close(); });
    addEventListener("keydown", (event) => {
      const typing = event.target && (event.target.tagName === "INPUT" || event.target.tagName === "TEXTAREA" || event.target.tagName === "SELECT" || event.target.isContentEditable);
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (finder.open) finder.close(); else show();
      } else if (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey && !finder.open) {
        event.preventDefault();
        show();
      }
    });
  }

  // ---- keyboard shortcuts, in one small window
  const keysDialog = document.createElement("dialog");
  keysDialog.className = "keys-dialog";
  keysDialog.setAttribute("aria-label", "Keyboard shortcuts");
  const keysBox = document.createElement("div");
  keysBox.className = "keys-box";
  const keysTitle = document.createElement("h2");
  keysTitle.textContent = "Keyboard shortcuts";
  const keysList = document.createElement("div");
  keysList.className = "keys-list";
  [
    ["Ctrl + K  or  /", "Find apps, themes, tools, pages and versions"],
    ["Up / Down", "Choose a result in the finder"],
    ["Enter", "Open the chosen result"],
    ["Esc", "Close the finder or this window"],
    ["?", "Show these shortcuts"],
    ["Left / Right", "Move between pictures in the viewer"],
  ].forEach(([keys, what]) => {
    const key = document.createElement("kbd");
    key.textContent = keys;
    const line = document.createElement("span");
    line.textContent = what;
    keysList.append(key, line);
  });
  const keysRow = document.createElement("div");
  keysRow.className = "row";
  const keysClose = document.createElement("button");
  keysClose.type = "button";
  keysClose.textContent = "Close";
  keysClose.addEventListener("click", () => keysDialog.close());
  keysRow.append(keysClose);
  keysBox.append(keysTitle, keysList, keysRow);
  keysDialog.append(keysBox);
  document.body.append(keysDialog);
  keysDialog.addEventListener("click", (event) => { if (event.target === keysDialog) keysDialog.close(); });
  const openKeys = () => {
    if (typeof keysDialog.showModal === "function") keysDialog.showModal(); else keysDialog.setAttribute("open", "");
  };
  const foot = one("footer .wide");
  if (foot) {
    const keysButton = document.createElement("button");
    keysButton.type = "button";
    keysButton.className = "keys-open";
    keysButton.textContent = "Keyboard shortcuts";
    keysButton.addEventListener("click", openKeys);
    foot.append(keysButton);
  }
  addEventListener("keydown", (event) => {
    const typing = event.target && (event.target.tagName === "INPUT" || event.target.tagName === "TEXTAREA" || event.target.tagName === "SELECT" || event.target.isContentEditable);
    if (event.key === "?" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
      if (document.querySelector("dialog[open]")) return;
      event.preventDefault();
      openKeys();
    }
  });

  // ---- a reading bar at the top, and a menu for small screens
  const progress = document.createElement("div");
  progress.className = "reading-bar";
  progress.setAttribute("aria-hidden", "true");
  const progressFill = document.createElement("i");
  progress.append(progressFill);
  document.body.append(progress);
  let progressWait = 0;
  const drawProgress = () => {
    progressWait = 0;
    const max = document.documentElement.scrollHeight - innerHeight;
    const part = max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 0;
    progressFill.style.transform = `scaleX(${part})`;
    progress.classList.toggle("on", part > 0.005);
  };
  addEventListener("scroll", () => { if (!progressWait) progressWait = requestAnimationFrame(drawProgress); }, { passive: true });
  addEventListener("resize", drawProgress);
  drawProgress();

  const header = one("header");
  const topNav = one("header .top");
  if (header && topNav) {
    const menu = document.createElement("button");
    menu.type = "button";
    menu.className = "menu-toggle";
    menu.textContent = "Menu";
    menu.setAttribute("aria-expanded", "false");
    menu.setAttribute("aria-label", "Open menu");
    if (!topNav.id) topNav.id = "site-menu";
    menu.setAttribute("aria-controls", topNav.id);
    topNav.after(menu);
    header.classList.add("menu-ready");
    const closeMenu = () => {
      header.classList.remove("open");
      menu.setAttribute("aria-expanded", "false");
      menu.setAttribute("aria-label", "Open menu");
      menu.textContent = "Menu";
    };
    const openMenu = () => {
      header.classList.add("open");
      menu.setAttribute("aria-expanded", "true");
      menu.setAttribute("aria-label", "Close menu");
      menu.textContent = "Close";
    };
    menu.addEventListener("click", () => {
      if (header.classList.contains("open")) closeMenu(); else openMenu();
    });
    every("header .top a").forEach((link) => link.addEventListener("click", closeMenu));
    const findButton = one("header .top-find");
    if (findButton) findButton.addEventListener("click", closeMenu);
    addEventListener("keydown", (event) => { if (event.key === "Escape" && header.classList.contains("open")) { closeMenu(); menu.focus(); } });
    addEventListener("pointerdown", (event) => { if (header.classList.contains("open") && !header.contains(event.target)) closeMenu(); });
    addEventListener("resize", () => { if (innerWidth > 1260 && header.classList.contains("open")) closeMenu(); });
    const drawHeader = () => header.classList.toggle("scrolled", scrollY > 8);
    addEventListener("scroll", drawHeader, { passive: true });
    drawHeader();
  }

  // ---- back to top for the long pages
  const up = document.createElement("button");
  up.type = "button";
  up.className = "to-top";
  up.textContent = "↑";
  up.setAttribute("aria-label", "Back to top");
  up.title = "Back to top";
  document.body.append(up);
  let scrollWait = 0;
  const checkTop = () => { scrollWait = 0; up.classList.toggle("on", scrollY > 650); };
  addEventListener("scroll", () => { if (!scrollWait) scrollWait = requestAnimationFrame(checkTop); }, { passive: true });
  up.addEventListener("click", () => scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }));
})();
