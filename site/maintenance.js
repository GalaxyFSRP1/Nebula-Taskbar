// Shows the maintenance screen on any page while maintenance.json says "on". The owner switches it with maker/Maintenance.bat.
(() => {
  const script = document.currentScript;
  const base = script && script.src ? script.src.replace(/site\/maintenance\.js(?:\?.*)?$/, "") : "";
  const draw = (data) => {
    if (document.documentElement.dataset.maintenance) return;
    document.documentElement.dataset.maintenance = "1";
    document.title = "Back soon - NebulaMapper Taskbar";
    const meta = document.createElement("meta");
    meta.name = "robots";
    meta.content = "noindex";
    document.head.append(meta);
    const body = document.body;
    body.className = "updating-page";
    body.replaceChildren();
    const main = document.createElement("main");
    main.className = "updating";
    main.id = "main";
    const wide = document.createElement("div");
    wide.className = "wide";
    const brand = document.createElement("p");
    brand.className = "eyebrow";
    brand.textContent = "NebulaMapper Taskbar";
    const title = document.createElement("h1");
    title.textContent = "We are updating the site";
    const card = document.createElement("div");
    card.className = "update-card";
    const spinner = document.createElement("span");
    spinner.className = "spinner";
    spinner.setAttribute("aria-hidden", "true");
    const text = document.createElement("p");
    text.className = "update-text";
    text.setAttribute("role", "status");
    text.textContent = (data && data.message) || "We are updating the website. It will be back in a few minutes.";
    const hint = document.createElement("p");
    hint.className = "small";
    hint.textContent = "The taskbar on your PC keeps working. This page tries again by itself every 30 seconds.";
    const again = document.createElement("button");
    again.type = "button";
    again.textContent = "Try again now";
    again.addEventListener("click", () => location.reload());
    card.append(spinner, text, hint, again);
    wide.append(brand, title, card);
    main.append(wide);
    body.append(main);
    setTimeout(() => location.reload(), 30000);
  };
  if (!base && location.protocol === "file:") return;
  fetch(`${base}maintenance.json?t=${Date.now()}`, { cache: "no-store" })
    .then((answer) => (answer.ok ? answer.json() : null))
    .then((data) => { if (data && data.on) draw(data); })
    .catch(() => {});
})();
