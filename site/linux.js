// Linux & niri page: live layer-shell popup anchor calculator (same maths as native.py PopupSurface).
(() => {
  const one = (id) => document.getElementById(id);
  const box = one("al-w");
  if (!box) return;
  const ids = ["al-w", "al-h", "al-bar", "al-pw", "al-ph", "al-cx"];
  const fields = {};
  ids.forEach((id) => { fields[id] = one(id); });
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const num = (id, fallback) => {
    const value = Number(fields[id] && fields[id].value);
    return Number.isFinite(value) ? value : fallback;
  };
  const setText = (id, text) => { const el = one(id); if (el) el.textContent = text; };

  const update = () => {
    const wide = clamp(Math.round(num("al-w", 1280)), 640, 3840);
    const high = clamp(Math.round(num("al-h", 800)), 480, 2160);
    const bar = clamp(Math.round(num("al-bar", 34)), 20, Math.min(90, high - 120));
    const most = Math.max(80, high - bar - 30);
    const popW = clamp(Math.round(num("al-pw", 360)), 160, Math.min(900, wide - 20));
    const popH = clamp(Math.round(num("al-ph", 230)), 80, most);
    const center = clamp(Math.round(num("al-cx", 980)), 0, wide);

    // native.py Popup.sit(): center over the part, clamp inside the screen, sit 8 px above the bar
    const x = Math.max(10, Math.min(center - Math.round(popW / 2), wide - popW - 9));
    const y = high - bar - popH - 8;
    const left = Math.max(0, x);
    const bottom = Math.max(0, high - (y + popH));
    const right = wide - (x + popW);

    setText("al-left", `${left} px`);
    setText("al-bottom", `${bottom} px`);
    setText("al-x", `${x} px`);
    setText("al-y", `${y} px`);
    const said = one("al-said");
    if (said) said.textContent = `set_anchor(bottom | left) · set_size(${popW}, ${popH}) · set_margin(top = 0, right = 0, bottom = ${bottom}, left = ${left})`;
    const note = one("al-note");
    if (note) {
      const clippedW = Math.round(num("al-pw", 360)) > wide - 20;
      const clippedH = Math.round(num("al-ph", 230)) > most;
      const off = center - Math.round(popW / 2) !== x;
      const notes = [];
      if (clippedW || clippedH) notes.push(`The popup was shrunk to fit inside ${wide} × ${high} with a ${bar} px bar.`);
      if (off && !clippedW) notes.push("The popup was nudged sideways so it stays inside the screen edges.");
      if (right < 9) notes.push("It ends 9 px from the right edge, matching the Qt popup clamp.");
      note.textContent = notes.join(" ") || "Anchored bottom and left, 8 px above the bar, no exclusive zone.";
    }

    const screen = one("al-view-pop");
    const barEl = one("al-view-bar");
    if (screen) {
      screen.style.left = `${(x / wide) * 100}%`;
      screen.style.top = `${(y / high) * 100}%`;
      screen.style.width = `${(popW / wide) * 100}%`;
      screen.style.height = `${(popH / high) * 100}%`;
      const small = one("al-view-margin");
      if (small) small.textContent = `L ${left} · B ${bottom}`;
    }
    if (barEl) barEl.style.height = `${(bar / high) * 100}%`;
  };

  ids.forEach((id) => {
    const el = fields[id];
    if (!el) return;
    el.addEventListener("input", update);
    el.addEventListener("change", update);
  });
  update();
})();
