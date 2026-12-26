// Docs: filter every section, highlight the current one, and let code blocks copy themselves.
(() => {
  const body = document.getElementById("docs-body");
  if (!body) return;
  const q = document.getElementById("docs-q");
  const count = document.getElementById("docs-count");
  const parts = Array.from(body.querySelectorAll(".doc-part"));
  const links = new Map(Array.from(document.querySelectorAll("#docs-nav a")).map((link) => [link.getAttribute("href").slice(1), link]));

  const filter = () => {
    const query = q ? q.value.trim().toLowerCase() : "";
    const words = query.split(/\s+/).filter(Boolean);
    let shown = 0;
    parts.forEach((part) => {
      const text = part.textContent.toLowerCase();
      const hit = !words.length || words.every((word) => text.includes(word));
      part.hidden = !hit;
      if (hit) shown += 1;
      const link = links.get(part.id);
      if (link) link.hidden = !hit;
    });
    if (count) {
      count.textContent = !query ? `${parts.length} sections` : shown ? `${shown} of ${parts.length} sections` : "No sections match that search.";
    }
    if (!query) spy();
  };

  let ticking = false;
  const spy = () => {
    ticking = false;
    let current = null;
    for (const part of parts) {
      if (part.hidden) continue;
      const top = part.getBoundingClientRect().top;
      if (top <= 140) current = part.id;
    }
    if (!current) {
      const first = parts.find((part) => !part.hidden);
      current = first ? first.id : null;
    }
    links.forEach((link, id) => {
      if (id === current) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    });
  };
  const onScroll = () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(spy);
  };

  if (q) q.addEventListener("input", filter);
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  window.addEventListener("hashchange", () => window.setTimeout(() => { spy(); }, 30));

  document.querySelectorAll(".doc-code").forEach((block) => {
    block.setAttribute("role", "button");
    block.setAttribute("tabindex", "0");
    const copy = async () => {
      try {
        await navigator.clipboard.writeText(block.textContent);
        block.classList.add("copied");
        window.setTimeout(() => block.classList.remove("copied"), 900);
      } catch {
        const range = document.createRange();
        range.selectNodeContents(block);
        const choice = window.getSelection();
        choice.removeAllRanges();
        choice.addRange(range);
      }
    };
    block.addEventListener("click", copy);
    block.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        copy();
      }
    });
  });

  filter();
  spy();
})();
