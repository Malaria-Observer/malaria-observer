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
from django.utils.csp import CSP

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


class CSPScopeMiddleware:
    """Adjust the Content Security Policy for the admin and for page previews.

    Place this after ``ContentSecurityPolicyMiddleware`` in ``MIDDLEWARE``, so
    it sees each response first on its way out and the CSP middleware reads
    the settings made here.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if getattr(request, "is_dummy", False) is True:
            self._allow_same_origin_framing(response)
        elif request.path_info.lstrip("/").startswith(
            tuple(settings.ADMIN_PATH_PREFIXES)
        ):
            # The Wagtail and Django admin use inline scripts and styles that
            # the site policy forbids, so they get no site policy. Cloudflare
            # Access already guards these paths. An empty config tells
            # Django's CSP middleware to add no header.
            response._csp_config = {}  # type: ignore[attr-defined]
            response._csp_ro_config = {}  # type: ignore[attr-defined]
        return response

    @staticmethod
    def _allow_same_origin_framing(response: HttpResponse) -> None:
        # Wagtail renders a page preview by running a dummy request through
        # this stack inside an admin view, and the admin shows the result in an
        # iframe. Use the site policy with frame-ancestors 'self', matching the
        # SAMEORIGIN that preview views set. The CSP middleware never replaces
        # a header that is already on the response, so the outer pass through
        # the admin path (which has no policy) leaves this one alone.
        for attr, config in (
            ("_csp_config", settings.SECURE_CSP),
            ("_csp_ro_config", settings.SECURE_CSP_REPORT_ONLY),
        ):
            setattr(
                response,
                attr,
                {**config, "frame-ancestors": [CSP.SELF]} if config else {},
            )


# Browser features the site doesn't use are switched off. Fullscreen stays on
# for the map's fullscreen control.
PERMISSIONS_POLICY = ", ".join(
    [
        "accelerometer=()",
        "autoplay=()",
        "camera=()",
        "display-capture=()",
        "encrypted-media=()",
        "fullscreen=(self)",
        "geolocation=()",
        "gyroscope=()",
        "magnetometer=()",
        "microphone=()",
        "midi=()",
        "payment=()",
        "picture-in-picture=()",
        "publickey-credentials-get=()",
        "screen-wake-lock=()",
        "sync-xhr=()",
        "usb=()",
        "xr-spatial-tracking=()",
    ]
)


class PermissionsPolicyMiddleware:
    """Add a Permissions-Policy header unless the response already has one."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
