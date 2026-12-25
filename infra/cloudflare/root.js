// Preserve existing exact .html paths; only the root needs an internal rewrite.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/" && (request.method === "GET" || request.method === "HEAD")) {
      url.pathname = "/index.html";
      return env.ASSETS.fetch(new Request(url, request));
    }
    return new Response("Not found", {status: 404});
  }
};
