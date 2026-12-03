"""Refuse requests that didn't come through the Cloudflare Worker.

Cloud Run serves each service on public ``*.run.app`` addresses as well as
through the Cloudflare Worker that proxies the custom domains. Requests sent
straight to ``run.app`` skip Cloudflare entirely, including Cloudflare Access
on the admin paths and on staging. The Worker adds a shared secret header to
every request it forwards; with ``REQUIRE_ORIGIN_SECRET`` on, any request
without the right value is refused before it reaches the rest of the app.
"""

import hmac
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden

ORIGIN_SECRET_HEADER = "HTTP_X_ORIGIN_SECRET"


class OriginSecretMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if (
            settings.REQUIRE_ORIGIN_SECRET
            and not self._is_wagtail_preview_request(request)
            and not self._has_valid_secret(request)
        ):
            return HttpResponseForbidden("Forbidden", content_type="text/plain")
        return self.get_response(request)

    @staticmethod
    def _is_wagtail_preview_request(request: HttpRequest) -> bool:
        # Wagtail renders a page preview by building a dummy request in Python
        # and running it through the whole middleware stack again. The dummy
        # request has no X-Origin-Secret header, but Wagtail marks it by
        # setting the ``is_dummy`` attribute on the request object. That is
        # safe to trust: a client can only send headers, query parameters and
        # a body, none of which can set a Python attribute on the request.
        # The dummy request is only built inside an admin view, and that
        # view's real request has already passed this check.
        return getattr(request, "is_dummy", False) is True

    @staticmethod
    def _has_valid_secret(request: HttpRequest) -> bool:
        expected: str = settings.ORIGIN_SECRET
        if not expected:
            # Fail closed: a missing secret must never mean "allow everything".
            return False
        supplied = request.META.get(ORIGIN_SECRET_HEADER, "")
        return hmac.compare_digest(supplied.encode(), expected.encode())
