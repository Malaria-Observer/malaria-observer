"""Tests for scripts/smoke-test.sh, run against a local HTTP server."""

import os
import subprocess
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "smoke-test.sh"

VERSION = "v0.1.25/1a2b3c4"
STYLESHEET = "/static/dist/css/site.0123abcd4567.css"

HOME = (
    f'<html><head><link rel="stylesheet" href="{STYLESHEET}"></head><body>'
    "<p>&copy; 2026 Malaria Observer &middot; Version 0.1.25/1a2b3c4</p>"
    "</body></html>"
)


@dataclass
class Site:
    """Responses by path (path with query): (status, body, extra headers)."""

    pages: dict[str, tuple[int, str, dict[str, str]]] = field(default_factory=dict)
    # Responses served once each, before the path's entry in pages.
    queued: dict[str, list[tuple[int, str, dict[str, str]]]] = field(
        default_factory=dict
    )
    requests: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    base_url: str = ""


def healthy_pages() -> dict[str, tuple[int, str, dict[str, str]]]:
    csp = {"Content-Security-Policy": "default-src 'self'"}
    return {
        "/": (200, HOME, csp),
        STYLESHEET: (200, "body {}", {"Content-Type": "text/css"}),
        "/explorer/table/?set=pf7": (200, "Showing 1 to 50 of 20864 samples.", csp),
        "/search/?query=pf7": (200, "results", csp),
        "/privacy/": (200, "privacy", csp),
        "/sitemap.xml": (200, "<urlset><url><loc>https://x/</loc></url></urlset>", {}),
        "/robots.txt": (200, "User-agent: *", {}),
    }


@pytest.fixture
def site() -> Iterator[Site]:
    state = Site(pages=healthy_pages())

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.requests.append((self.path, dict(self.headers.items())))
            queue = state.queued.get(self.path)
            if queue:
                status, body, headers = queue.pop(0)
            else:
                status, body, headers = state.pages.get(
                    self.path, (404, "Not found", {})
                )
            data = body.encode()
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.base_url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()


def run(
    base_url: str, version: str = VERSION, **extra_env: str
) -> subprocess.CompletedProcess[str]:
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.lower().endswith("_proxy") and not name.startswith("CF_ACCESS_")
    }
    env.update(SMOKE_ATTEMPTS="2", SMOKE_DELAY="0", **extra_env)
    return subprocess.run(
        ["bash", str(SCRIPT), base_url, version],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_healthy_site_passes(site: Site) -> None:
    result = run(site.base_url)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAIL" not in result.stdout
    assert "ok    GET / (200, Version 0.1.25/1a2b3c4)" in result.stdout
    assert f"ok    GET {STYLESHEET} (200)" in result.stdout
    assert "of 20864 samples" in result.stdout
    assert "ok    GET /smoke-test-page-that-does-not-exist/ (404)" in result.stdout
    assert result.stdout.rstrip().endswith("Smoke test passed.")


def test_trailing_slash_and_version_without_v(site: Site) -> None:
    result = run(site.base_url + "/", version="0.1.25/1a2b3c4")

    assert result.returncode == 0, result.stdout + result.stderr
    assert site.requests[0][0] == "/"


def test_old_version_fails_after_retrying(site: Site) -> None:
    status, body, headers = site.pages["/"]
    site.pages["/"] = (
        status,
        body.replace("0.1.25/1a2b3c4", "0.1.24/e3474e6"),
        headers,
    )

    result = run(site.base_url)

    assert result.returncode == 1
    assert 'footer shows "Version 0.1.24/e3474e6"' in result.stdout
    assert [path for path, _ in site.requests].count("/") == 2


def test_new_version_after_a_retry_passes(site: Site) -> None:
    site.queued["/"] = [(503, "starting", {})]

    result = run(site.base_url)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "home page not ready (status 503, attempt 1 of 2)" in result.stdout


def test_another_version_with_the_same_prefix_fails(site: Site) -> None:
    status, body, headers = site.pages["/"]
    site.pages["/"] = (
        status,
        body.replace("0.1.25/1a2b3c4", "0.1.25+1/9f8e7d6"),
        headers,
    )

    result = run(site.base_url, version="v0.1.25")

    assert result.returncode == 1


@pytest.mark.parametrize(
    ("path", "status", "message"),
    [
        (STYLESHEET, 404, f"FAIL  GET {STYLESHEET}: expected 200"),
        ("/explorer/table/?set=pf7", 500, "FAIL  GET /explorer/table/?set=pf7"),
        ("/search/?query=pf7", 500, "FAIL  GET /search/?query=pf7: expected 200"),
        ("/privacy/", 404, "FAIL  GET /privacy/: expected 200"),
        ("/robots.txt", 500, "FAIL  GET /robots.txt: expected 200"),
    ],
)
def test_a_failing_page_fails(site: Site, path: str, status: int, message: str) -> None:
    site.pages[path] = (status, "error", {})

    result = run(site.base_url)

    assert result.returncode == 1
    assert message in result.stdout
    assert "Smoke test failed: 1 check(s)." in result.stdout


def test_table_without_sample_count_fails(site: Site) -> None:
    site.pages["/explorer/table/?set=pf7"] = (200, "No samples.", {})

    result = run(site.base_url)

    assert result.returncode == 1
    assert 'no "of <n> samples"' in result.stdout


def test_sitemap_without_locations_fails(site: Site) -> None:
    site.pages["/sitemap.xml"] = (200, "<urlset></urlset>", {})

    result = run(site.base_url)

    assert result.returncode == 1
    assert 'GET /sitemap.xml: no "<loc>"' in result.stdout


def test_missing_csp_header_fails(site: Site) -> None:
    status, body, _ = site.pages["/"]
    site.pages["/"] = (status, body, {})

    result = run(site.base_url)

    assert result.returncode == 1
    assert "no Content-Security-Policy header" in result.stdout


def test_missing_stylesheet_link_fails(site: Site) -> None:
    status, body, headers = site.pages["/"]
    site.pages["/"] = (status, body.replace(STYLESHEET, "/static/x.css"), headers)

    result = run(site.base_url)

    assert result.returncode == 1
    assert "no link to /static/dist/css/site.<hash>.css" in result.stdout


def test_404_page_answering_200_fails(site: Site) -> None:
    site.pages["/smoke-test-page-that-does-not-exist/"] = (200, "oops", {})

    result = run(site.base_url)

    assert result.returncode == 1
    assert "expected 404" in result.stdout


def test_cloudflare_challenge_is_reported(site: Site) -> None:
    site.pages["/"] = (403, "challenge", {"cf-mitigated": "challenge"})

    result = run(site.base_url)

    assert result.returncode == 1
    assert "cf-mitigated: challenge" in result.stdout


def test_unreachable_site_fails() -> None:
    result = run("http://127.0.0.1:9")

    assert result.returncode == 1
    assert "status: 000" in result.stdout


def test_access_headers_sent_but_never_printed(site: Site) -> None:
    result = run(
        site.base_url,
        CF_ACCESS_CLIENT_ID="test-client-id.access",
        CF_ACCESS_CLIENT_SECRET="test-client-secret-value",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    for _, headers in site.requests:
        assert headers["CF-Access-Client-Id"] == "test-client-id.access"
        assert headers["CF-Access-Client-Secret"] == "test-client-secret-value"
    assert "test-client" not in result.stdout + result.stderr


def test_no_access_headers_without_a_token(site: Site) -> None:
    run(site.base_url)

    for _, headers in site.requests:
        assert "CF-Access-Client-Id" not in headers
        assert "CF-Access-Client-Secret" not in headers


def test_half_a_token_is_refused(site: Site) -> None:
    result = run(site.base_url, CF_ACCESS_CLIENT_ID="test-client-id.access")

    assert result.returncode == 2
    assert "Set both" in result.stderr
    assert site.requests == []


def test_usage_without_arguments() -> None:
    result = subprocess.run(
        ["bash", str(SCRIPT)], capture_output=True, text=True, timeout=10
    )

    assert result.returncode == 2
    assert "Usage:" in result.stderr
