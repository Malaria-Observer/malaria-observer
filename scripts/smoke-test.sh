#!/bin/bash
#
# scripts/smoke-test.sh
#
# Check that a deployed site answers, and that it runs the expected version:
#
#   bash scripts/smoke-test.sh https://malaria.observer v0.1.25/1a2b3c4
#
# The production deploy workflow runs it straight after `gcloud run deploy`,
# with the APP_VERSION it deployed, so a revision that starts but can't
# render pages (a missing static file, a settings or database error, a broken
# template) turns the run red. It goes through the public address
# (Cloudflare, the Worker, then Cloud Run), the same path visitors take.
#
# Checks, in order:
#   - the home page: 200, the footer shows the version, a CSP header is set
#     (tried up to SMOKE_ATTEMPTS times, SMOKE_DELAY seconds apart, to ride
#     out a cold start);
#   - the stylesheet the home page links to: 200 (static files collected);
#   - the explorer table for Pf7: 200 and "of <n> samples" (database);
#   - search, privacy, sitemap.xml and robots.txt: 200;
#   - a page that doesn't exist: 404 (the 404 page renders).
#
# Staging isn't checked from CI: it is behind Cloudflare Access, and CI
# holds no Access service token. To check a site behind Access, set
# CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET. They are sent from a
# temporary file, so they never appear on a command line or in the output.
#
# Exit status: 0 when every check passes, 1 when any fails, 2 on bad usage.

set -euo pipefail

if [ "$#" -ne 2 ] || [ -z "$1" ] || [ -z "$2" ]; then
    echo "Usage: $0 <base URL> <expected APP_VERSION>" >&2
    exit 2
fi

base=${1%/}
# The footer drops the leading "v" (core/context_processors.py).
version=${2#v}
attempts=${SMOKE_ATTEMPTS:-10}
delay=${SMOKE_DELAY:-6}
user_agent="malaria-observer-smoke-test (+https://github.com/Malaria-Observer/malaria-observer)"

client_id=${CF_ACCESS_CLIENT_ID:-}
client_secret=${CF_ACCESS_CLIENT_SECRET:-}
if { [ -n "$client_id" ] && [ -z "$client_secret" ]; } ||
    { [ -z "$client_id" ] && [ -n "$client_secret" ]; }; then
    echo "Set both CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET, or neither." >&2
    exit 2
fi

workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
body="$workdir/body"
head="$workdir/head"

curl_args=(--silent --show-error --max-time 20 --user-agent "$user_agent"
    --output "$body" --dump-header "$head" --write-out '%{http_code}')
if [ -n "$client_id" ]; then
    (
        umask 077
        printf 'CF-Access-Client-Id: %s\nCF-Access-Client-Secret: %s\n' \
            "$client_id" "$client_secret" > "$workdir/access-headers"
    )
    curl_args+=(--header "@$workdir/access-headers")
fi

failures=0

# fetch <path>: request base URL + path; set $status (000 if curl failed).
fetch() {
    : > "$body"
    : > "$head"
    status=$(curl "${curl_args[@]}" "$base$1" 2>"$workdir/curl-error") || true
    status=${status:-000}
}

ok() {
    echo "ok    $1"
}

fail() {
    echo "FAIL  $1"
    echo "      status: $status"
    if [ -s "$workdir/curl-error" ]; then
        echo "      curl: $(head -c 300 "$workdir/curl-error")"
    fi
    # Cloudflare marks the responses it answers itself (a challenge, Access).
    grep -i -E '^(cf-mitigated|location|server):' "$head" | sed 's/^/      /' || true
    failures=$((failures + 1))
}

# check <path> <expected status> [fixed text the body must contain]
check() {
    local path=$1 expected=$2 text=${3:-}
    fetch "$path"
    if [ "$status" != "$expected" ]; then
        fail "GET $path: expected $expected"
    elif [ -n "$text" ] && ! grep -q -F -- "$text" "$body"; then
        fail "GET $path: no \"$text\" in the page"
    else
        ok "GET $path ($status)"
    fi
}

echo "Smoke test of $base, expecting version $version"

# 1. Home page, retried until the new version answers.
footer="Version $version</p>"
attempt=1
while :; do
    fetch "/"
    if [ "$status" = "200" ] && grep -q -F -- "$footer" "$body"; then
        break
    fi
    if [ "$attempt" -ge "$attempts" ]; then
        break
    fi
    echo "      home page not ready (status $status, attempt $attempt of $attempts)"
    attempt=$((attempt + 1))
    sleep "$delay"
done

if [ "$status" != "200" ]; then
    fail "GET /: expected 200"
elif ! grep -q -F -- "$footer" "$body"; then
    shown=$(grep -o -E 'Version [^<]*' "$body" | head -n 1 || true)
    fail "GET /: footer shows \"${shown:-no version}\", not \"Version $version\""
else
    ok "GET / (200, Version $version)"
    if grep -q -i '^content-security-policy:' "$head"; then
        ok "GET / sets Content-Security-Policy"
    else
        fail "GET /: no Content-Security-Policy header"
    fi

    # 2. The stylesheet, under its hashed name.
    stylesheet=$(grep -o -E 'href="/static/dist/css/site\.[0-9a-f]+\.css"' "$body" | head -n 1 || true)
    stylesheet=${stylesheet#href=\"}
    stylesheet=${stylesheet%\"}
    if [ -z "$stylesheet" ]; then
        fail "GET /: no link to /static/dist/css/site.<hash>.css"
    else
        check "$stylesheet" 200
    fi
fi

# 3. Pages that read the database, and the rest.
fetch "/explorer/table/?set=pf7"
if [ "$status" != "200" ]; then
    fail "GET /explorer/table/?set=pf7: expected 200"
elif ! grep -q -E 'of [0-9]+ samples' "$body"; then
    fail "GET /explorer/table/?set=pf7: no \"of <n> samples\" in the page"
else
    ok "GET /explorer/table/?set=pf7 (200, $(grep -o -E 'of [0-9]+ samples' "$body" | head -n 1))"
fi

check "/search/?query=pf7" 200
check "/privacy/" 200
check "/sitemap.xml" 200 "<loc>"
check "/robots.txt" 200
check "/smoke-test-page-that-does-not-exist/" 404

if [ "$failures" -gt 0 ]; then
    echo "Smoke test failed: $failures check(s)."
    exit 1
fi
echo "Smoke test passed."
