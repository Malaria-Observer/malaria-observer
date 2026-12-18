# Cloudflare Workers

The custom domains (`malaria.observer`, `www.malaria.observer` and
`staging.malaria.observer`) are served through Cloudflare Workers that proxy
to the Cloud Run services, because Cloud Run domain mapping isn't available
in `europe-west3`.

| Code | Settings | Worker | Cloud Run service |
| --- | --- | --- | --- |
| `production-proxy.js` | `wrangler.production.jsonc` | `malaria-observer-production-proxy` | `malaria-observer-production` |
| `staging-proxy.js` | `wrangler.staging.jsonc` | `malaria-observer-staging-proxy` | `malaria-observer-staging` |

Both Workers answer any `www.` host, and any plain `http` request, with a 308
redirect to the same path and query on `https` and the apex domain, before
proxying. They always call Cloud Run over `https`, because the origin secret
travels in a request header. Cloudflare's **Always Use HTTPS** setting (SSL/TLS
-> Edge Certificates) should also be on, so `http` is upgraded before the
Worker runs.

## Deploying

These files are the source of truth for each Worker's code and settings
(routes, compatibility date, logs). Don't change a Worker in the dashboard: the
next deploy overwrites code, routes and settings with what is here. Both
configurations turn off the `workers.dev` address and version URLs, which
would otherwise reach the Worker without going through Cloudflare Access.

Wrangler is pinned in this folder's `package.json` (exact version, lock file)
and runs on the Mac only. It is not part of the site's build, and the
Docker image leaves this folder out.

Credentials: one account API token per Worker, each in its own file in
`malaria-observer_resources/secrets/` (`chmod 600`, never in the repository):
`.env.cloudflare-staging` and `.env.cloudflare-production`, each with these
lines:

```text
CLOUDFLARE_API_TOKEN=<that environment's token>
CLOUDFLARE_ACCOUNT_ID=<account id>
WRANGLER_SEND_METRICS=false
```

Each token has two policies: the Workers role **Editor** on its own Worker
only (scope **Specified Workers**), and **Workers Routes: Edit** and **Zone:
Read** on `malaria.observer` (scope **Specified Domains**). Routes belong to
the zone, so either token can change any route on `malaria.observer`; the
split means a production deploy needs the production file on purpose. Each
command below loads the file in a subshell, so the token doesn't stay in the
terminal.

Install the pinned Wrangler (scripts off, as for the site's packages):

```sh
cd infra/cloudflare && npm ci --ignore-scripts
```

Check, then deploy, staging first:

```sh
cd infra/cloudflare && (set -a; . ../../../malaria-observer_resources/secrets/.env.cloudflare-staging; set +a; npx wrangler deploy --config wrangler.staging.jsonc --dry-run)
cd infra/cloudflare && (set -a; . ../../../malaria-observer_resources/secrets/.env.cloudflare-staging; set +a; npx wrangler deploy --config wrangler.staging.jsonc)
```

**First deploy of a Worker last changed in the dashboard** (both Workers, once,
in December 2026; again after any change made in the dashboard): before
deploying, Wrangler compares the dashboard's settings with the config, and
reads the routes for that through an account-wide API that refuses tokens
scoped to one Worker (403, code 10000; workers-sdk issue #16436). It only reads
them when the config lists routes, so deploy once from a copy without them,
which leaves the routes as they are, then deploy normally:

```sh
cd infra/cloudflare && sed '/"routes": \[/,/^  \],/d' wrangler.staging.jsonc > first-deploy.staging.jsonc && (set -a; . ../../../malaria-observer_resources/secrets/.env.cloudflare-staging; set +a; npx wrangler deploy --config first-deploy.staging.jsonc); rm -f first-deploy.staging.jsonc
```

After that the Worker counts as deployed by Wrangler, and the comparison is
skipped.

Then check staging in the browser, and that its `workers.dev` address doesn't
answer, before deploying production the same way with
`.env.cloudflare-production` and `wrangler.production.jsonc`. After production, run the smoke test from the
repository's root: `bash scripts/smoke-test.sh https://malaria.observer <version>`.

With that environment's file loaded, `npx wrangler deployments list --config
wrangler.<env>.jsonc` lists recent deployments, and `npx wrangler rollback
--config wrangler.<env>.jsonc` goes back (it asks which version).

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

To rotate it, staging first: add a new Secret Manager version, pipe it into
the Worker secret, then point the Cloud Run service at that version straight
away (the old value stops working at that point):

```sh
cd infra/cloudflare && (set -a; . ../../../malaria-observer_resources/secrets/.env.cloudflare-staging; set +a; gcloud secrets versions access <version> --secret=staging-origin-secret --project=malaria-observer | npx wrangler secret put ORIGIN_SECRET --config wrangler.staging.jsonc)
```

`wrangler secret put` deploys the Worker straight away. The value never
appears on screen or on a command line. Between that command and the Cloud
Run update, requests through the Worker get 403. Disable the old version, and
destroy it a week later.
