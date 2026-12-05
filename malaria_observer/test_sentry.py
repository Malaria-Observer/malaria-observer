"""Tests for the Sentry setup in settings/sentry.py.

Each test starts the real SDK with the options staging and production use,
with a transport that keeps envelopes in memory instead of sending them, and
sends requests through Django's WSGI handler: Sentry reads request headers in
its WSGI wrapper, which Django's test client skips.
"""

import logging
from collections.abc import Iterator
from typing import Any
from wsgiref.util import setup_testing_defaults

import pytest
import sentry_sdk
from django.core.handlers.wsgi import WSGIHandler
from django.http import HttpRequest, HttpResponse
from django.test import override_settings
from django.urls import path
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from malaria_observer.settings.sentry import init_sentry

pytestmark = pytest.mark.django_db

DSN = "https://public@sentry.example.invalid/1"
SECRET = "test-origin-secret-value"
CLIENT_IP = "203.0.113.7"


def failing_view(request: HttpRequest) -> HttpResponse:
    raise RuntimeError("Sentry test error")


def logging_view(request: HttpRequest) -> HttpResponse:
    logging.getLogger(__name__).error("Sentry test message")
    return HttpResponse("ok")


urlpatterns = [path("fail/", failing_view), path("log/", logging_view)]


class MemoryTransport(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.envelopes: list[Envelope] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.envelopes.append(envelope)


@pytest.fixture
def envelopes(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Envelope]]:
    """Starts Sentry through init_sentry, keeping what it would send."""
    # The SDK prints setup hints when it thinks a coding agent is running.
    monkeypatch.setenv("SENTRY_AGENT_HINTS", "0")
    transport = MemoryTransport()
    real_init = sentry_sdk.init

    def init_with_memory_transport(*args: Any, **kwargs: Any) -> None:
        real_init(*args, transport=transport, **kwargs)

    monkeypatch.setattr(sentry_sdk, "init", init_with_memory_transport)
    init_sentry(dsn=DSN, environment="test")
    try:
        with override_settings(ROOT_URLCONF=__name__):
            yield transport.envelopes
    finally:
        sentry_sdk.get_client().close()
        sentry_sdk.get_global_scope().set_client(None)


def wsgi_get(path_info: str, host: str = "testserver") -> str:
    """Sends a GET request through Django's WSGI handler; returns the status."""
    environ: dict[str, Any] = {}
    setup_testing_defaults(environ)
    environ.update(
        {
            "PATH_INFO": path_info,
            "HTTP_HOST": host,
            "REMOTE_ADDR": CLIENT_IP,
            "HTTP_X_FORWARDED_FOR": CLIENT_IP,
            "HTTP_CF_CONNECTING_IP": CLIENT_IP,
            "HTTP_X_ORIGIN_SECRET": SECRET,
        }
    )
    statuses: list[str] = []

    def start_response(status: str, headers: Any, exc_info: Any = None) -> Any:
        statuses.append(status)
        return lambda data: None

    # Typed as a plain WSGI application: Sentry wraps the response.
    app: Any = WSGIHandler()
    response = app(environ, start_response)
    try:
        b"".join(response)
    finally:
        response.close()
    return statuses[0]


def sent_events(envelopes: list[Envelope]) -> list[Any]:
    sentry_sdk.flush()
    return [e for envelope in envelopes if (e := envelope.get_event()) is not None]


# Lines of source code Sentry sends around each stack frame. They include this
# file's own constants when a frame is here (failing_view), so they are left
# out of the search for request data.
SOURCE_CONTEXT_KEYS = {"pre_context", "context_line", "post_context"}


def private_values_in(value: Any, where: str = "") -> list[str]:
    """Lists where SECRET or CLIENT_IP appears in a payload, source lines aside."""
    if isinstance(value, dict):
        return [
            found
            for key, item in value.items()
            if key not in SOURCE_CONTEXT_KEYS
            for found in private_values_in(item, f"{where}.{key}")
        ]
    if isinstance(value, list):
        return [
            found
            for index, item in enumerate(value)
            for found in private_values_in(item, f"{where}[{index}]")
        ]
    if isinstance(value, str) and (SECRET in value or CLIENT_IP in value):
        return [where]
    return []


def assert_nothing_private_sent(envelopes: list[Envelope]) -> None:
    found = [
        place
        for envelope in envelopes
        for item in envelope.items
        for place in private_values_in(item.payload.json, str(item.type))
    ]
    assert found == []


def assert_request_headers_filtered(event: Any) -> None:
    headers = event["request"]["headers"]
    assert headers["X-Origin-Secret"] == "[Filtered]"
    assert headers["X-Forwarded-For"] == "[Filtered]"
    assert headers["Cf-Connecting-Ip"] == "[Filtered]"
    assert "REMOTE_ADDR" not in event["request"].get("env", {})
    assert "ip_address" not in event.get("user", {})


def test_unhandled_view_error_is_reported_without_private_data(
    envelopes: list[Envelope],
) -> None:
    assert wsgi_get("/fail/").startswith("500")

    events = sent_events(envelopes)
    assert len(events) == 1
    event = events[0]
    assert event["environment"] == "test"
    assert event["exception"]["values"][-1]["type"] == "RuntimeError"
    assert_request_headers_filtered(event)
    assert_nothing_private_sent(envelopes)


def test_error_log_record_is_reported_as_in_sentry_sdk_2(
    envelopes: list[Envelope],
) -> None:
    # Django answers 400 and logs the DisallowedHost at ERROR on
    # django.security.DisallowedHost; only the logging integration reports it.
    assert wsgi_get("/fail/", host="attacker.example").startswith("400")

    events = sent_events(envelopes)
    assert len(events) == 1
    event = events[0]
    assert event["logger"] == "django.security.DisallowedHost"
    assert_request_headers_filtered(event)
    assert_nothing_private_sent(envelopes)


def test_error_message_is_reported_without_a_stack_trace(
    envelopes: list[Envelope],
) -> None:
    assert wsgi_get("/log/").startswith("200")

    events = sent_events(envelopes)
    assert len(events) == 1
    event = events[0]
    assert event["logger"] == __name__
    assert "threads" not in event
    assert "stacktrace" not in event
    assert "exception" not in event
    assert_request_headers_filtered(event)
    assert_nothing_private_sent(envelopes)


def test_log_records_are_not_sent_to_sentry_logs(
    envelopes: list[Envelope],
) -> None:
    assert wsgi_get("/fail/").startswith("500")

    sent_events(envelopes)
    item_types = {item.type for envelope in envelopes for item in envelope.items}
    assert "event" in item_types
    assert "log" not in item_types


def test_requests_send_no_session_counts(envelopes: list[Envelope]) -> None:
    assert wsgi_get("/fail/").startswith("500")
    assert wsgi_get("/fail/", host="attacker.example").startswith("400")

    sent_events(envelopes)
    item_types = {item.type for envelope in envelopes for item in envelope.items}
    assert item_types == {"event"}
