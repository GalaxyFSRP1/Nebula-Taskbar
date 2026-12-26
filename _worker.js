// NebulaMapper website Worker.
// Serves the docs, guide and download pages directly on their own subdomains,
// then falls back to the static assets for everything else.
const PAGES = {
  "docs.nebulataskbar.onyqos.com": { page: "/docs", path: "/docs" },
  "guide.nebulataskbar.onyqos.com": { page: "/guide", path: "/guide" },
  "download.nebulataskbar.onyqos.com": { page: "/download", path: "/download" }
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const host = url.hostname.toLowerCase();
    const entry = PAGES[host];

    if (entry && (request.method === "GET" || request.method === "HEAD")) {
      if (url.pathname === "/" || url.pathname === "/index.html") {
        const target = new URL(entry.page, url.origin);
        target.search = url.search;
        return env.ASSETS.fetch(new Request(target.toString(), request));
      }
      if (url.pathname === entry.path || url.pathname === entry.path + "/" || url.pathname === entry.page) {
        return Response.redirect(new URL("/", url.origin).toString(), 301);
      }
    }

    return env.ASSETS.fetch(request);
  }
};
