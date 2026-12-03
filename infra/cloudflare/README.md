# Cloudflare Workers

The custom domains (`malaria.observer`, `www.malaria.observer` and
`staging.malaria.observer`) are served through Cloudflare Workers that proxy
to the Cloud Run services, because Cloud Run domain mapping isn't available
in `europe-west3`.

| File | Worker | Cloud Run service |
| --- | --- | --- |
| `production-proxy.js` | `malaria-observer-production-proxy` | `malaria-observer-production` |
| `staging-proxy.js` | `malaria-observer-staging-proxy` | `malaria-observer-staging` |

Both Workers answer any `www.` host, and any plain `http` request, with a 308
redirect to the same path and query on `https` and the apex domain, before
proxying. They always call Cloud Run over `https`, because the origin secret
travels in a request header. Cloudflare's **Always Use HTTPS** setting (SSL/TLS
-> Edge Certificates) should also be on, so `http` is upgraded before the
Worker runs.

These files are the source of truth. To deploy a change, paste the file into
the Worker's code editor in the Cloudflare dashboard and deploy it there.

## Origin secret

Each Worker sends an `X-Origin-Secret` header. Staging and production Django
settings set `REQUIRE_ORIGIN_SECRET = True`, and
`malaria_observer.middleware.OriginSecretMiddleware` refuses (403) any request
without the right value. This stops anyone using the public `run.app`
addresses to get round Cloudflare Access.

The value is stored twice, and both copies must match:

- Google Secret Manager: `staging-origin-secret` and `production-origin-secret`,
  readable by each environment's Cloud Run service account and passed to the
  service as `ORIGIN_SECRET` by the deploy workflows.
- Cloudflare: a Worker secret named `ORIGIN_SECRET` on each Worker.

To rotate it: add a new Secret Manager version, update the Worker secret, then
redeploy the Cloud Run service (the old value stops working at that point).
