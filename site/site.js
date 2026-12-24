// Everything on the page is there without this. It adds the themes, the copy button and how often it was downloaded.
(() => {
  const root = document.documentElement;
  const paint = (colors) => ["--a", "--b", "--c"].forEach((name, i) => root.style.setProperty(name, colors[i]));
  let kept = null;
  try { kept = localStorage.getItem("theme"); } catch { /* private window */ }

  const themes = [...document.querySelectorAll(".themes button")];
  const pick = (button) => {
    paint(button.dataset.colors.split(" "));
    themes.forEach((one) => one.setAttribute("aria-pressed", String(one === button)));
    try { localStorage.setItem("theme", button.dataset.colors); } catch { /* private window */ }
  };
  themes.forEach((button) => button.addEventListener("click", () => pick(button)));
  if (/^(#[0-9a-f]{6} ?){3}$/i.test(kept || "")) {
    paint(kept.split(" "));
    themes.forEach((one) => one.setAttribute("aria-pressed", String(one.dataset.colors === kept)));
  }

  document.querySelectorAll(".copy").forEach((button) => button.addEventListener("click", async () => {
    const text = button.parentElement.querySelector("pre").textContent.trim();
    try { await navigator.clipboard.writeText(text); button.textContent = "Copied"; }
    catch { button.textContent = "Press Ctrl+C"; getSelection().selectAllChildren(button.parentElement.querySelector("pre")); }
    setTimeout(() => { button.textContent = "Copy"; }, 2500);
  }));

  // On Linux the other button is the one you want
  if (/Linux/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent)) {
    const [windows, linux] = document.querySelectorAll(".go [data-for]");
    if (linux) { windows.classList.remove("main"); linux.classList.add("main"); linux.after(windows); }
  }

  const facts = document.querySelector("[data-repo]");
  if (facts && location.protocol === "https:") {
    fetch(`https://api.github.com/repos/${facts.dataset.repo}/releases?per_page=100`).then((answer) => (answer.ok ? answer.json() : [])).then((all) => {
      if (!all.length) return;
      const many = all.reduce((sum, one) => sum + one.assets.reduce((n, file) => n + file.download_count, 0), 0);
      const day = new Date(all[0].published_at).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
      facts.textContent += `, from ${day}` + (many >= 10 ? `. Downloaded ${many.toLocaleString()} times` : "");
    }).catch(() => {});
  }
})();
