"""Error reporting with Sentry, used by the staging and production settings.

sentry-sdk 3 collects more by default than 2.x did with
``send_default_pii=False`` (visitors' IP addresses, request bodies, and
stack-frame variables without any scrubbing), and no longer adds the logging
integration by itself. The options below keep 2.x's behaviour.
"""

import logging

import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import LoggingIntegration

# Extra terms for the SDK's denylist of header, cookie and query parameter
# names, which already filters names containing auth, token, secret, password,
# key, session, csrf and the like. These cover forwarding and client IP headers
# (X-Forwarded-For, CF-Connecting-IP), as sentry-sdk 3's migration guide does to
# match 2.x's send_default_pii=False.
PRIVATE_NAME_TERMS = ["forwarded", "-ip", "remote-", "via", "-user"]


def init_sentry(dsn: str, environment: str) -> None:
    if dsn:
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            integrations=[
                DjangoIntegration(),
                # As in 2.x: ERROR log records become issues, INFO and above are
                # kept as breadcrumbs for them, and nothing is sent to Sentry Logs.
                LoggingIntegration(
                    level=None,
                    event_level=logging.ERROR,
                    breadcrumb_level=logging.INFO,
                ),
            ],
            traces_sample_rate=0.0,
            # No per-request session counts (release health, unused: no release
            # is set), so Sentry hears from the site only when there is an error.
            auto_session_tracking=False,
            # As in 2.x: a log message without an exception is sent without the
            # current stack, which 3.x attaches by default. That stack holds the
            # WSGI frames' environ (every request header), and makes Sentry group
            # messages by where they were logged rather than by their text.
            attach_stacktrace=False,
            data_collection={
                "user_info": False,
                "http_bodies": [],
                "graphql": {"document": False, "variables": False},
                "gen_ai": {"inputs": False, "outputs": False},
                "mcp": {"inputs": False, "outputs": False},
                "database_query_data": False,
                "queues": False,
                "http_headers": {
                    "request": {"mode": "denylist", "terms": PRIVATE_NAME_TERMS},
                },
                "cookies": {"mode": "denylist", "terms": PRIVATE_NAME_TERMS},
                "url_query_params": {"mode": "denylist", "terms": PRIVATE_NAME_TERMS},
                # The SDK's own denylist (secret, token, password, key, ...).
                "stack_frame_variables": {"mode": "denylist"},
            },
        )
