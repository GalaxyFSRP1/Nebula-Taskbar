// Pods page: a local simulation of the AirPods panel that reads the librepods status shape.
(() => {
  const root = document.querySelector("#pods-demo");
  if (!root) return;
  const one = (name) => root.querySelector(name);
  const every = (name) => [...root.querySelectorAll(name)];
  const jsonBox = one("#pods-json");
  const said = one("#pods-said");
  const command = one("#pods-command");

  const level = { unknown: -1 };
  const pod = (raw) => {
    const p = raw && typeof raw === "object" ? raw : {};
    const available = p.available === true;
    const value = Number.isFinite(Number(p.level)) ? Number(p.level) : level.unknown;
    return {
      available,
      level: available ? Math.max(0, Math.min(100, value)) : level.unknown,
      charging: p.charging === true,
      in_ear: p.in_ear === true,
    };
  };
  const bool = (value, fallback, present) => (present ? value === true : fallback);

  const normalize = (parsed) => {
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed) || !("schema_version" in parsed)) {
      return { error: "The librepods status file carried no schema_version", raw: null };
    }
    const schema = Number(parsed.schema_version) || 0;
    if (schema > 1) {
      return { error: `librepods speaks status schema ${schema}, this panel reads 1`, schema_too_new: true, raw: parsed };
    }
    const is_pro = parsed.is_pro_series === true;
    const is_headset = parsed.is_headset === true;
    const status = {
      connected: parsed.connected === true,
      device_name: String(parsed.device_name || ""),
      model_name: String(parsed.model_name || ""),
      is_pro_series: is_pro,
      is_headset,
      supports_noise_off: parsed.supports_noise_off !== false,
      supports_noise_control: bool(parsed.supports_noise_control, true, "supports_noise_control" in parsed),
      supports_adaptive: bool(parsed.supports_adaptive, is_pro, "supports_adaptive" in parsed),
      supports_conversational_awareness: bool(parsed.supports_conversational_awareness, is_pro, "supports_conversational_awareness" in parsed),
      supports_one_bud_anc: bool(parsed.supports_one_bud_anc, is_pro, "supports_one_bud_anc" in parsed),
      noise_mode: Number.isFinite(Number(parsed.noise_mode)) ? Number(parsed.noise_mode) : -1,
      adaptive_noise_level: Number.isFinite(Number(parsed.adaptive_noise_level)) ? Math.max(0, Math.min(100, Number(parsed.adaptive_noise_level))) : 0,
      one_bud_anc: parsed.one_bud_anc_mode === true,
      conversational_awareness: parsed.conversational_awareness === true,
      ear_detection_behavior: [0, 1, 2].includes(Number(parsed.ear_detection_behavior)) ? Number(parsed.ear_detection_behavior) : 0,
      lid_state: [0, 1].includes(Number(parsed.lid_state)) ? Number(parsed.lid_state) : 2,
      left: pod(parsed.left),
      right: pod(parsed.right),
      case_battery: pod(parsed.case),
      headset: pod(parsed.headset),
      error: "",
      raw: parsed,
    };
    return status;
  };

  const modesFor = (status) => {
    if (!status.supports_noise_control) return [];
    const list = [];
    if (status.supports_noise_off) list.push(0);
    list.push(2);
    if (status.supports_adaptive) list.push(3);
    list.push(1);
    return list;
  };
  const modeName = (mode) => ({ 0: "Off", 1: "Noise Cancellation", 2: "Transparency", 3: "Adaptive" }[mode] || "Unknown");
  const modeShort = (mode) => ({ 0: "Off", 1: "ANC", 2: "Transparency", 3: "Adaptive" }[mode] || "Offline");
  const modeVerb = (mode) => ({ 0: "noise:off", 1: "noise:anc", 2: "noise:transparency", 3: "noise:adaptive" }[mode] || "");
  const earNames = ["Pause when one is out", "Pause when both are out", "Never pause"];
  const earVerbs = ["ear:one", "ear:both", "ear:off"];
  const lidNames = { 0: "Open", 1: "Closed" };
  const hasBattery = (s) => {
    if (s.is_headset) return s.headset.level !== level.unknown;
    return [s.left, s.right, s.case_battery].some((p) => p.level !== level.unknown);
  };
  const hasAirpods = (s) => s.connected && !s.error;

  const presets = {
    pro: {
      schema_version: 1,
      connected: true,
      device_name: "Aiden's AirPods Pro",
      model_name: "AirPods Pro (2nd generation)",
      is_pro_series: true,
      is_headset: false,
      noise_mode: 1,
      adaptive_noise_level: 50,
      one_bud_anc_mode: false,
      conversational_awareness: true,
      ear_detection_behavior: 0,
      lid_state: 1,
      supports_noise_control: true,
      supports_noise_off: true,
      supports_adaptive: true,
      supports_conversational_awareness: true,
      supports_one_bud_anc: true,
      left: { available: true, level: 82, charging: false, in_ear: true },
      right: { available: true, level: 79, charging: false, in_ear: true },
      case: { available: true, level: 64, charging: true },
      headset: { available: false, level: 0, charging: false, in_ear: false },
    },
    max: {
      schema_version: 1,
      connected: true,
      device_name: "Living room AirPods Max",
      model_name: "AirPods Max",
      is_pro_series: true,
      is_headset: true,
      noise_mode: 1,
      adaptive_noise_level: 30,
      one_bud_anc_mode: false,
      conversational_awareness: true,
      ear_detection_behavior: 0,
      lid_state: 2,
      supports_noise_control: true,
      supports_noise_off: true,
      supports_adaptive: true,
      supports_conversational_awareness: true,
      supports_one_bud_anc: false,
      left: { available: false, level: 0, charging: false, in_ear: false },
      right: { available: false, level: 0, charging: false, in_ear: false },
      case: { available: false, level: 0, charging: false },
      headset: { available: true, level: 74, charging: false, in_ear: false },
    },
    buds: {
      schema_version: 1,
      connected: true,
      device_name: "AirPods 4",
      model_name: "AirPods 4",
      is_pro_series: false,
      is_headset: false,
      noise_mode: 2,
      adaptive_noise_level: 0,
      one_bud_anc_mode: false,
      conversational_awareness: false,
      ear_detection_behavior: 1,
      lid_state: 0,
      supports_noise_control: true,
      supports_noise_off: true,
      supports_adaptive: false,
      supports_conversational_awareness: false,
      supports_one_bud_anc: false,
      left: { available: true, level: 96, charging: false, in_ear: false },
      right: { available: true, level: 94, charging: false, in_ear: false },
      case: { available: true, level: 100, charging: false },
    },
    off: {
      schema_version: 1,
      connected: false,
      device_name: "",
      model_name: "",
      is_pro_series: false,
      is_headset: false,
      noise_mode: -1,
      adaptive_noise_level: 0,
      one_bud_anc_mode: false,
      conversational_awareness: false,
      ear_detection_behavior: 0,
      lid_state: 2,
      supports_noise_control: true,
      supports_noise_off: true,
      left: { available: false, level: 0, charging: false, in_ear: false },
      right: { available: false, level: 0, charging: false, in_ear: false },
      case: { available: false, level: 0, charging: false },
    },
    old: {
      schema_version: 1,
      connected: true,
      device_name: "Older daemon AirPods Pro",
      model_name: "AirPods Pro",
      is_pro_series: true,
      is_headset: false,
      noise_mode: 3,
      adaptive_noise_level: 65,
      one_bud_anc_mode: false,
      conversational_awareness: false,
      ear_detection_behavior: 0,
      lid_state: 0,
      left: { available: true, level: 48, charging: false, in_ear: true },
      right: { available: true, level: 51, charging: false, in_ear: true },
      case: { available: true, level: 20, charging: false },
    },
    stopped: null,
  };

  let current = null;
  let source = null; // raw object backing the demo so simulated controls can update the JSON box
  let stopped = false;
  let skipSync = false;
  let adaptTimer = 0;
  let lastRaw = "";

  const setSaid = (text, bad = false) => {
    said.textContent = text;
    said.classList.toggle("bad", bad);
  };
  const setJson = (raw) => {
    const text = raw === null ? "" : JSON.stringify(raw, null, 2);
    skipSync = true;
    jsonBox.value = text;
    lastRaw = text;
    skipSync = false;
  };
  const updateRow = (key, title, value, charging, note) => {
    const row = one(`[data-pods-row="${key}"]`);
    if (!row) return;
    const show = value !== level.unknown;
    row.hidden = !show;
    if (!show) return;
    const name = row.querySelector("span");
    const meter = row.querySelector(".pods-meter i");
    const num = row.querySelector("b");
    name.textContent = title + (note ? ` · ${note}` : "");
    num.textContent = `${value}%`;
    meter.style.width = `${Math.max(0, Math.min(100, value))}%`;
    meter.classList.toggle("low", value <= 20 && !charging);
    meter.classList.toggle("charging", charging);
  };

  const render = (status, missing = false) => {
    current = status;
    stopped = missing;
    const id = (name) => one(name);
    const airpods = !missing && !status.error && status.connected;
    id("#pods-glyph").textContent = status && status.is_headset ? "\ue95b" : "\ue7f6";
    id("#pods-glyph").classList.toggle("off", !airpods);
    id("#pods-title").textContent = missing || status.error ? "Pods" : status.model_name || status.device_name || "AirPods";
    const meta = missing
      ? "librepods is not running"
      : status.error
        ? (status.schema_too_new ? "Unsupported status schema" : "Status file problem")
        : airpods
          ? `Connected${status.noise_mode >= 0 ? ` · ${modeName(status.noise_mode)}` : ""}`
          : "Not connected";
    id("#pods-meta").textContent = meta;
    id("#pods-pill").textContent = airpods ? modeShort(status.noise_mode) : "Offline";
    const notice = missing
      ? "librepods is not running. Start the daemon, then apply the status file again."
      : status.error || (airpods ? "" : "No earbuds connected. Open the case or connect your AirPods to see battery and listening controls.");
    id("#pods-notice").hidden = !notice;
    id("#pods-notice").textContent = notice;

    const battery = !missing && !status.error && hasBattery(status);
    id("#pods-battery").hidden = !battery;
    if (battery) {
      if (status.is_headset) {
        every(".pods-row").forEach((row) => { row.hidden = row.dataset.podsRow !== "headset"; });
        updateRow("headset", "Headphones", status.headset.level, status.headset.charging, status.headset.charging ? "Charging" : "");
      } else {
        updateRow("left", "Left", status.left.level, status.left.charging, status.left.charging ? "Charging" : status.left.in_ear ? "In ear" : "");
        updateRow("right", "Right", status.right.level, status.right.charging, status.right.charging ? "Charging" : status.right.in_ear ? "In ear" : "");
        const caseNote = status.case_battery.charging ? "Charging" : lidNames[status.lid_state] || "";
        updateRow("case", "Case", status.case_battery.level, status.case_battery.charging, caseNote);
      }
    }

    const modes = airpods ? modesFor(status) : [];
    id("#pods-listen").hidden = !modes.length;
    id("#pods-listen-note").textContent = modes.length ? `${modes.length} mode${modes.length === 1 ? "" : "s"} on this model` : "";
    every("[data-pods-mode]").forEach((btn) => {
      const mode = Number(btn.dataset.podsMode);
      const on = modes.includes(mode);
      btn.hidden = !on;
      btn.classList.toggle("on", on && status.noise_mode === mode);
      btn.setAttribute("aria-pressed", String(on && status.noise_mode === mode));
    });
    const adaptive = airpods && status.supports_adaptive && status.noise_mode === 3;
    id("#pods-adapt").hidden = !adaptive;
    if (adaptive) {
      id("#pods-adapt-slider").value = String(status.adaptive_noise_level);
      id("#pods-adapt-out").textContent = `${status.adaptive_noise_level}%`;
    }
    const caVisible = airpods && status.supports_conversational_awareness;
    const oneVisible = airpods && status.supports_one_bud_anc;
    id("#pods-options").hidden = !caVisible && !oneVisible && !airpods;
    id("#pods-ca-row").hidden = !caVisible;
    id("#pods-onebud-row").hidden = !oneVisible;
    id("#pods-ca").setAttribute("aria-checked", String(Boolean(caVisible && status.conversational_awareness)));
    id("#pods-onebud").setAttribute("aria-checked", String(Boolean(oneVisible && status.one_bud_anc)));
    const earVisible = airpods;
    root.querySelector(".pods-ear-row").hidden = !earVisible;
    id("#pods-ear").textContent = earNames[status.ear_detection_behavior] || earNames[0];
    id("#pods-ear-note").textContent = "Pause earbuds based on whether you are wearing them";
  };

  const readRaw = () => {
    const text = jsonBox.value.trim();
    if (!text) return { missing: true };
    try {
      return { raw: JSON.parse(text) };
    } catch {
      return { error: "Could not read the librepods status file" };
    }
  };
  const applyText = (quiet = false) => {
    const result = readRaw();
    if (result.missing) {
      source = null;
      render(normalize({}), true);
      if (!quiet) setSaid("No status file yet: showing how the panel looks when librepods is not running.", false);
      return;
    }
    if (result.error) {
      source = null;
      render({ error: result.error, raw: null }, false);
      if (!quiet) setSaid(result.error, true);
      return;
    }
    source = result.raw;
    const status = normalize(result.raw);
    render(status, false);
    if (!quiet) setSaid(status.error ? status.error : "Status applied. Battery and controls now match the file.", Boolean(status.error));
  };

  const log = (verb) => {
    command.textContent = `librepods-ctl ${verb}  → simulated in this page`;
    command.classList.add("sent");
    clearTimeout(log._timer);
    log._timer = setTimeout(() => command.classList.remove("sent"), 1600);
  };
  const saveSource = () => { if (source) setJson(source); };

  // ---- presets
  every("[data-pods-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.podsPreset;
      every("[data-pods-preset]").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      if (key === "stopped") {
        setJson(null);
        applyText(true);
        command.textContent = "Waiting for a control.";
        setSaid("Showing the panel when librepods is not running. The status file is missing.", false);
        return;
      }
      const raw = JSON.parse(JSON.stringify(presets[key]));
      setJson(raw);
      applyText(true);
      const label = key === "old" ? "Older daemon (missing capability flags fall back to the Pro series)" : btn.textContent;
      setSaid(`${label}: loaded a sample status.json. Click the panel controls to simulate commands.`, false);
      command.textContent = "Waiting for a control.";
    });
  });

  // ---- apply pasted JSON
  one("#pods-apply").addEventListener("click", () => applyText(false));
  jsonBox.addEventListener("input", () => {
    if (!skipSync && jsonBox.value !== lastRaw) lastRaw = jsonBox.value;
  });
  one("#pods-copy").addEventListener("click", async () => {
    const text = jsonBox.value || "{\"schema_version\": 1, \"connected\": true}";
    try {
      await navigator.clipboard.writeText(text);
      setSaid("Copied the sample status.json to the clipboard.", false);
    } catch {
      jsonBox.focus();
      jsonBox.select();
      setSaid("Select the text and copy it with Ctrl+C.", false);
    }
  });

  // ---- simulated controls
  const requireLive = () => {
    if (!source) return false;
    const status = normalize(source);
    if (status.error) {
      setSaid(status.error, true);
      return false;
    }
    if (!status.connected) {
      setSaid("Connect your AirPods before sending a control.", true);
      return false;
    }
    return true;
  };
  every("[data-pods-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!requireLive()) return;
      const mode = Number(btn.dataset.podsMode);
      const status = normalize(source);
      if (!modesFor(status).includes(mode)) return;
      source.noise_mode = mode;
      saveSource();
      render(normalize(source), false);
      log(modeVerb(mode));
    });
  });
  one("#pods-adapt-slider").addEventListener("input", (event) => {
    if (!requireLive()) return;
    const value = Math.max(0, Math.min(100, Math.round(Number(event.target.value) / 5) * 5));
    source.adaptive_noise_level = value;
    saveSource();
    render(normalize(source), false);
    one("#pods-adapt-out").textContent = `${value}%`;
    clearTimeout(adaptTimer);
    adaptTimer = setTimeout(() => log(`adaptive:${value}`), 230);
  });
  one("#pods-ca").addEventListener("click", () => {
    if (!requireLive()) return;
    const status = normalize(source);
    if (!status.supports_conversational_awareness) return;
    source.conversational_awareness = !status.conversational_awareness;
    saveSource();
    render(normalize(source), false);
    log(`ca:${source.conversational_awareness ? "on" : "off"}`);
  });
  one("#pods-onebud").addEventListener("click", () => {
    if (!requireLive()) return;
    const status = normalize(source);
    if (!status.supports_one_bud_anc) return;
    source.one_bud_anc_mode = !status.one_bud_anc;
    saveSource();
    render(normalize(source), false);
    log(`onebud:${source.one_bud_anc_mode ? "on" : "off"}`);
  });
  one("#pods-ear").addEventListener("click", () => {
    if (!requireLive()) return;
    const status = normalize(source);
    const next = (status.ear_detection_behavior + 1) % 3;
    source.ear_detection_behavior = next;
    saveSource();
    render(normalize(source), false);
    log(earVerbs[next]);
  });

  // ---- maybe the user pasted a real librepods file path? Nothing else to do; start on the Pro sample.
  const first = every("[data-pods-preset]")[0];
  if (first) first.click();
})();
