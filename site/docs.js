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

  if (q) {
    q.addEventListener("input", filter);
    q.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        q.value = "";
        filter();
        q.blur();
      } else if (event.key === "Enter") {
        const first = parts.find((part) => !part.hidden);
        if (first) {
          event.preventDefault();
          history.replaceState(null, "", `#${first.id}`);
          first.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      }
    });
  }
  document.addEventListener("keydown", (event) => {
    if (event.ctrlKey && event.shiftKey && event.key.toLowerCase() === "f" && q) {
      event.preventDefault();
      q.focus();
      q.select();
    }
  });
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  window.addEventListener("hashchange", () => window.setTimeout(() => { spy(); }, 30));

  // Copy a direct link to every section heading
  parts.forEach((part) => {
    const heading = part.querySelector("h2");
    if (!heading) return;
    const link = document.createElement("button");
    link.type = "button";
    link.className = "doc-link";
    link.textContent = "Copy link";
    link.setAttribute("aria-label", `Copy a link to ${heading.textContent}`);
    link.addEventListener("click", async () => {
      const address = `${location.origin}${location.pathname}#${part.id}`;
      let ok = false;
      try {
        await navigator.clipboard.writeText(address);
        ok = true;
      } catch {
        ok = false;
      }
      link.textContent = ok ? "Copied" : "Copy failed";
      window.setTimeout(() => { link.textContent = "Copy link"; }, 1600);
    });
    heading.append(" ", link);
  });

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
