// NebulaMapper website Worker.
// Each subdomain is one page: docs, guide or download at the root, plus the
// assets that page needs. Every other path opens on the main site instead.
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
const CLEAN_PAGES = new Set(["docs", "guide", "download"]);
const ASSET_FILES = new Set([
  "/maintenance.html", "/maintenance.json", "/robots.txt", "/sitemap.xml", "/favicon.ico"
]);

function pageName(pathname) {
  let path = pathname;
  if (path.length > 1) path = path.replace(/\/+$/, "");
  if (path === "/" || path === "/index" || path === "/index.html") return "index";
  const match = path.match(/^\/([a-z0-9-]+)(?:\.html)?$/);
  return match && SITE_PAGES.has(match[1]) ? match[1] : "";
}

function isAsset(pathname) {
  if (pathname.startsWith("/site/") || pathname.startsWith("/preview-")) return true;
  return ASSET_FILES.has(pathname);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const host = url.hostname.toLowerCase();
    const entry = PAGES[host];

    if (entry && (request.method === "GET" || request.method === "HEAD")) {
      if (url.pathname === "/") {
        const target = new URL(entry.page, url.origin);
        target.search = url.search;
        return env.ASSETS.fetch(new Request(target.toString(), request));
      }
      const name = pageName(url.pathname);
      if (name === entry.name) {
        const root = new URL("/", url.origin);
        root.search = url.search;
        return Response.redirect(root.toString(), 301);
      }
      if (name === "index") {
        return Response.redirect(MAIN, 301);
      }
      if (name) {
        const target = new URL(CLEAN_PAGES.has(name) ? "/" + name : "/" + name + ".html", MAIN);
        target.search = url.search;
        return Response.redirect(target.toString(), 301);
      }
      if (!isAsset(url.pathname)) {
        const target = new URL(MAIN);
        target.search = url.search;
        return Response.redirect(target.toString(), 302);
      }
    }

    return env.ASSETS.fetch(request);
  }
};
