// Cloudflare Worker: malaria-observer-production-proxy
//
// Proxies the custom domain to the Cloud Run service, which can't use Cloud
// Run domain mapping in europe-west3. Deployed by pasting this file into the
// Worker's code editor in the Cloudflare dashboard; keep the two in step.
//
// ORIGIN_SECRET is a Worker secret (Settings -> Variables and Secrets), with
// the same value as the production-origin-secret secret in Google Secret Manager.
// Django refuses any request without it, so the run.app address can't be
// used to get round Cloudflare Access.

export default {
  async fetch(request, env) {
    // Redirect www. to the apex domain, and http to https, keeping the path
    // and query. (Cloudflare's "Always Use HTTPS" does the second too; this
    // keeps it true if that setting is ever turned off.)
    const requestUrl = new URL(request.url);
    if (
      requestUrl.hostname.startsWith("www.") ||
      requestUrl.protocol !== "https:"
    ) {
      requestUrl.hostname = requestUrl.hostname.replace(/^www\./, "");
      requestUrl.protocol = "https:";
      return Response.redirect(requestUrl.toString(), 308);
    }

    if (!env.ORIGIN_SECRET) {
      return new Response("Service misconfigured", { status: 500 });
    }

    // Always reach Cloud Run over HTTPS: the origin secret travels in a
    // header, and an http request would get Google's redirect to the run.app
    // address passed back to the visitor.
    const url = new URL(request.url);
    url.protocol = "https:";
    url.hostname = "malaria-observer-production-147133052108.europe-west3.run.app";

    const originalHost = request.headers.get("Host");
    const newRequest = new Request(url, request);
    newRequest.headers.set("X-Forwarded-Host", originalHost);
    newRequest.headers.set("X-Forwarded-Proto", "https");
    newRequest.headers.set("X-Origin-Secret", env.ORIGIN_SECRET);

    return fetch(newRequest);
  },
};
