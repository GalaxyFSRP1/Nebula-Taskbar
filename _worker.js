// NebulaMapper website Worker.
// One clean address per page on the main site, one page per subdomain, and
// permanent redirects from old .html addresses, trailing slashes and aliases.
const MAIN_HOST = "nebulataskbar.onyqos.com";
const MAIN = "https://nebulataskbar.onyqos.com/";
const PAGES = {
  "docs.nebulataskbar.onyqos.com": { page: "/docs", name: "docs" },
  "guide.nebulataskbar.onyqos.com": { page: "/guide", name: "guide" },
  "download.nebulataskbar.onyqos.com": { page: "/download", name: "download" }
};
const SITE_PAGES = new Set([
  "features", "apps", "playground", "tools", "themes", "download", "docs",
  "guide", "linux", "pods", "changes"
]);
const ALIASES = {
  changelog: "changes", "whats-new": "changes", whatsnew: "changes", "release-notes": "changes",
  documentation: "docs", manual: "docs", "text-tools": "tools", texttools: "tools"
};
const ASSET_FILES = new Set([
  "/maintenance.html", "/maintenance.json", "/robots.txt", "/sitemap.xml", "/favicon.ico"
]);

function isAsset(pathname) {
  if (pathname.startsWith("/site/") || pathname.startsWith("/preview-")) return true;
  return ASSET_FILES.has(pathname);
}

// Reads /docs, /docs/, /docs.html, /changelog and friends into one page name.
function readPage(pathname) {
  let path = pathname;
  if (path.length > 1) path = path.replace(/\/+$/, "");
  if (path === "/" || path === "/index" || path === "/index.html") return { name: "index", clean: "/" };
  const match = path.match(/^\/([a-z0-9-]+)(?:\.html)?$/);
  if (!match) return null;
  const name = ALIASES[match[1]] || match[1];
  if (name === "index") return { name: "index", clean: "/" };
  if (!SITE_PAGES.has(name)) return null;
  return { name, clean: "/" + name };
}

function to(target, url, status) {
  const address = new URL(target, url.origin);
  if (url.search) address.search = url.search;
  return Response.redirect(address.toString(), status);
}

function toMain(target, url, status) {
  const address = new URL(target, MAIN);
  if (url.search) address.search = url.search;
  return Response.redirect(address.toString(), status);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const host = url.hostname.toLowerCase();
    const writable = request.method === "GET" || request.method === "HEAD";

    // www is only another name for the main site.
    if (host === "www." + MAIN_HOST) {
      const address = new URL(MAIN);
      address.pathname = url.pathname;
      address.search = url.search;
      return Response.redirect(address.toString(), 301);
    }

    const entry = PAGES[host];
    if (entry && writable) {
      if (url.pathname === "/") {
        const target = new URL(entry.page, url.origin);
        target.search = url.search;
        return env.ASSETS.fetch(new Request(target.toString(), request));
      }
      const page = readPage(url.pathname);
      if (page) {
        // The page's own subdomain stays at its root, with everything else on the main site.
        if (page.name === entry.name) return to("/", url, 301);
        if (page.name === "index") return toMain("/", url, 301);
        return toMain(page.clean, url, 301);
      }
      if (!isAsset(url.pathname)) return toMain("/", url, 302);
      return env.ASSETS.fetch(request);
    }

    // Main site: clean addresses are canonical.
    if (host === MAIN_HOST && writable) {
      if (url.pathname === "/") return env.ASSETS.fetch(request);
      const page = readPage(url.pathname);
      if (page) {
        if (url.pathname !== page.clean) return to(page.clean, url, 301);
        return env.ASSETS.fetch(request);
      }
      if (url.pathname.length > 1 && url.pathname.endsWith("/") && !isAsset(url.pathname)) {
        return to(url.pathname.replace(/\/+$/, ""), url, 301);
      }
    }

    return env.ASSETS.fetch(request);
  }
};
