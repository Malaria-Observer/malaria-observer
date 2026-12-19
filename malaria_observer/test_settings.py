"""Tests for the per-environment settings modules.

The staging and production modules are loaded in a subprocess, never in the
test process: they read real environment values and set up cloud storage, and
importing them here could leak that into the settings the other tests use.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.test import TestCase, override_settings

BASE_DIR = Path(__file__).resolve().parent.parent

DEPLOYED_MODULES = {
    "malaria_observer.settings.staging": "https://staging.malaria.observer",
    "malaria_observer.settings.production": "https://malaria.observer",
}

# Imports the settings module named in argv[1] and prints what the tests check.
SCRIPT = """
import importlib
import json
import sys

module = importlib.import_module(sys.argv[1])
base = importlib.import_module("malaria_observer.settings.base")

names = [
    "CLOUDFLARE_WEB_ANALYTICS_TOKEN",
    "CSRF_COOKIE_SECURE",
    "DEBUG",
    "REQUIRE_ORIGIN_SECRET",
    "SECURE_CSP",
    "SECURE_CSP_REPORT_ONLY",
    "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    "SECURE_HSTS_PRELOAD",
    "SECURE_HSTS_SECONDS",
    "SECURE_PROXY_SSL_HEADER",
    "SECURE_SSL_REDIRECT",
    "SESSION_COOKIE_SECURE",
    "SILENCED_SYSTEM_CHECKS",
    "STORAGES",
    "WAGTAILADMIN_BASE_URL",
    "WAGTAILDOCS_EXTENSIONS",
    "X_FRAME_OPTIONS",
]
values = {name: getattr(module, name, None) for name in names}
values["BASE_STORAGES"] = base.STORAGES
values["BASE_SITE_CSP"] = base.SITE_CSP
print(json.dumps(values))
"""


# Imports the settings module named in argv[1], which starts Sentry when
# SENTRY_DSN is set, and prints what the Sentry client was started with.
SENTRY_SCRIPT = """
import importlib
import json
import sys

import sentry_sdk

importlib.import_module(sys.argv[1])
client = sentry_sdk.get_client()
print(
    json.dumps(
        {
            "active": client.is_active(),
            "environment": client.options["environment"],
            "integrations": sorted(client.integrations),
        }
    )
)
"""


# Imports the settings module named in argv[1], configures logging with its
# LOGGING (as Django does at startup) and logs what a 404, a 500 and an app
# message would; the JSON lines go to stdout.
LOGGING_SCRIPT = """
import importlib
import logging
import logging.config
import sys

module = importlib.import_module(sys.argv[1])
logging.config.dictConfig(module.LOGGING)
logging.getLogger("django.request").warning("Not Found: /.env")
logging.getLogger("django.request").error("Internal Server Error: /broken")
logging.getLogger("django.security.csrf").warning("Forbidden (CSRF cookie not set.): /")
logging.getLogger("explorer").info('Imported "pf7"')
"""


def run_settings_script(
    module: str, extra_env: dict[str, str] | None = None, script: str = SCRIPT
) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "SECRET_KEY": "dummy-settings-test-secret-key",
        "DATABASE_URL": "sqlite:///dummy.db",
        "GS_BUCKET_NAME": "dummy-bucket",
        "GS_PROJECT_ID": "dummy-project",
        "SENTRY_DSN": "",
        "CLOUDFLARE_WEB_ANALYTICS_TOKEN": "",
        **(extra_env or {}),
    }
    return subprocess.run(
        [sys.executable, "-c", script, module],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )


def load_settings(
    module: str, extra_env: dict[str, str] | None = None
) -> dict[str, Any]:
    result = run_settings_script(module, extra_env)
    result.check_returncode()
    values: dict[str, Any] = json.loads(result.stdout)
    return values


@pytest.fixture(params=sorted(DEPLOYED_MODULES))
def deployed(request: pytest.FixtureRequest) -> tuple[str, dict[str, Any]]:
    return request.param, load_settings(request.param)


def test_deployed_settings_require_the_origin_secret(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert values["DEBUG"] is False
    assert values["REQUIRE_ORIGIN_SECRET"] is True


@pytest.mark.parametrize("module", sorted(DEPLOYED_MODULES))
def test_deployed_settings_start_sentry_when_a_dsn_is_set(module: str) -> None:
    # The other tests load these modules with SENTRY_DSN empty, so Sentry's
    # options are only checked here: an option the installed sentry-sdk doesn't
    # accept makes the import fail.
    result = run_settings_script(
        module,
        {
            "SENTRY_DSN": "https://public@sentry.example.invalid/1",
            "ENVIRONMENT": "settings-test",
            # The SDK prints setup hints when it thinks a coding agent is running.
            "SENTRY_AGENT_HINTS": "0",
        },
        script=SENTRY_SCRIPT,
    )
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["active"] is True
    assert values["environment"] == "settings-test"
    assert {"django", "logging"} <= set(values["integrations"])


def test_deployed_settings_use_the_environments_own_admin_base_url(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    module, values = deployed
    assert values["WAGTAILADMIN_BASE_URL"] == DEPLOYED_MODULES[module]


def test_deployed_settings_redirect_to_https_and_use_secure_cookies(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SESSION_COOKIE_SECURE"] is True
    assert values["CSRF_COOKIE_SECURE"] is True


def test_deployed_settings_trust_the_workers_forwarded_protocol(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert values["SECURE_PROXY_SSL_HEADER"] == ["HTTP_X_FORWARDED_PROTO", "https"]


def test_deployed_settings_send_hsts_for_a_year_without_subdomains_or_preload(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert values["SECURE_HSTS_SECONDS"] == 31536000
    # Not set by the modules, so Django's default (off) applies.
    assert not values["SECURE_HSTS_INCLUDE_SUBDOMAINS"]
    assert not values["SECURE_HSTS_PRELOAD"]
    # Only the two warnings about those deliberate omissions are silenced.
    assert values["SILENCED_SYSTEM_CHECKS"] == ["security.W005", "security.W021"]


def test_deployed_settings_refuse_framing_by_default(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert values["X_FRAME_OPTIONS"] == "DENY"


def test_deployed_settings_do_not_accept_zip_documents(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert "zip" not in values["WAGTAILDOCS_EXTENSIONS"]


def test_deployed_settings_store_media_in_gcs_and_static_files_hashed(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    storages = values["STORAGES"]
    assert storages["default"]["BACKEND"] == (
        "storages.backends.gcloud.GoogleCloudStorage"
    )
    assert storages["default"]["OPTIONS"]["bucket_name"] == "dummy-bucket"
    assert storages["staticfiles"]["BACKEND"] == (
        "whitenoise.storage.CompressedManifestStaticFilesStorage"
    )


def test_importing_deployed_settings_leaves_base_storages_alone(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    base_storages = values["BASE_STORAGES"]
    assert base_storages["default"] == {
        "BACKEND": "django.core.files.storage.FileSystemStorage"
    }


VALID_TOKENS = ["0123456789abcdef", "A" * 64, "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7"]
INVALID_TOKENS = [
    "short",
    "a" * 15,
    "a" * 65,
    'abcdef0123456789"',
    "abcdef0123456789<",
    "abcdef0123456789@x",
    "abcdef0123456789 ",
    "abcdef0123456789\n",
    "abcdef-0123456789",
    "abcdef0123456789'}</script>",
]


def test_analytics_token_is_empty_by_default(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    _, values = deployed
    assert values["CLOUDFLARE_WEB_ANALYTICS_TOKEN"] == ""


@pytest.mark.parametrize("token", VALID_TOKENS)
def test_valid_analytics_token_is_accepted(
    deployed: tuple[str, dict[str, Any]], token: str
) -> None:
    module, _ = deployed
    values = load_settings(module, {"CLOUDFLARE_WEB_ANALYTICS_TOKEN": token})
    assert values["CLOUDFLARE_WEB_ANALYTICS_TOKEN"] == token


@pytest.mark.parametrize("token", INVALID_TOKENS)
def test_invalid_analytics_token_stops_startup(
    deployed: tuple[str, dict[str, Any]], token: str
) -> None:
    module, _ = deployed
    result = run_settings_script(module, {"CLOUDFLARE_WEB_ANALYTICS_TOKEN": token})
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "CLOUDFLARE_WEB_ANALYTICS_TOKEN" in result.stderr


def test_base_settings_work_for_plain_http_development() -> None:
    assert settings.SECURE_SSL_REDIRECT is False
    assert settings.SESSION_COOKIE_SECURE is False
    assert settings.CSRF_COOKIE_SECURE is False
    assert settings.SECURE_HSTS_SECONDS == 0
    assert settings.WAGTAILADMIN_BASE_URL == "http://localhost:8000"
    assert settings.X_FRAME_OPTIONS == "DENY"
    assert "zip" not in settings.WAGTAILDOCS_EXTENSIONS


class HttpsRedirectTests(TestCase):
    """The redirect (as the deployed settings turn it on) must not loop for
    requests that arrive through the Worker, which marks them as HTTPS."""

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_plain_http_request_is_redirected_to_https(self) -> None:
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "https://testserver/robots.txt")

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_request_the_worker_forwarded_as_https_is_not_redirected(self) -> None:
        response = self.client.get(
            "/robots.txt", headers={"x-forwarded-proto": "https"}
        )
        self.assertEqual(response.status_code, 200)


# Checks that loading the deployed modules above didn't change this process's
# own settings. They are loaded in subprocesses, so nothing can leak, whatever
# order pytest runs the tests in.
def test_test_process_still_uses_local_storage() -> None:
    assert settings.STORAGES["default"]["BACKEND"] == (
        "django.core.files.storage.FileSystemStorage"
    )
    assert settings.STORAGES["staticfiles"]["BACKEND"] == (
        "django.contrib.staticfiles.storage.StaticFilesStorage"
    )
    assert "GS_BUCKET_NAME" not in settings.STORAGES["default"].get("OPTIONS", {})
    assert "malaria_observer.settings.staging" not in sys.modules
    assert "malaria_observer.settings.production" not in sys.modules


def test_deployed_settings_log_json_for_cloud_logging_without_4xx_warnings(
    deployed: tuple[str, dict[str, Any]],
) -> None:
    module, _ = deployed
    result = run_settings_script(module, script=LOGGING_SCRIPT)
    result.check_returncode()
    entries = [json.loads(line) for line in result.stdout.splitlines()]
    assert [(e["severity"], e["name"], e["message"]) for e in entries] == [
        ("ERROR", "django.request", "Internal Server Error: /broken"),
        (
            "WARNING",
            "django.security.csrf",
            "Forbidden (CSRF cookie not set.): /",
        ),
        ("INFO", "explorer", 'Imported "pf7"'),
    ]
