// NebulaMapper website Worker.
// Serves the docs, guide and download pages directly on their own subdomains.
// Links to other pages of the site leave the subdomain and open on the main site.
const MAIN = "https://nebulataskbar.onyqos.com";
const PAGES = {
  "docs.nebulataskbar.onyqos.com": { page: "/docs", path: "/docs" },
  "guide.nebulataskbar.onyqos.com": { page: "/guide", path: "/guide" },
  "download.nebulataskbar.onyqos.com": { page: "/download", path: "/download" }
};
const OTHER_PAGES = new Set([
  "/index.html", "/features.html", "/apps.html", "/playground.html", "/tools.html",
  "/themes.html", "/download.html", "/docs.html", "/guide.html", "/linux.html",
  "/pods.html", "/changes.html", "/404.html", "/maintenance.html"
]);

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
      if (url.pathname === entry.path || url.pathname === entry.path + "/" || url.pathname === entry.path + ".html") {
        return Response.redirect(new URL("/", url.origin).toString(), 301);
      }
      if (OTHER_PAGES.has(url.pathname)) {
        const target = new URL(url.pathname === "/index.html" ? "/" : url.pathname, MAIN);
        target.search = url.search;
        return Response.redirect(target.toString(), 301);
      }
    }

    return env.ASSETS.fetch(request);
  }
};
