from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from malaria_observer.middleware import OriginSecretMiddleware

SECRET = "test-origin-secret-value"


def ok_view(request: HttpRequest) -> HttpResponse:
    return HttpResponse("ok")


class OriginSecretMiddlewareTests(SimpleTestCase):
    def setUp(self) -> None:
        self.factory = RequestFactory()
        self.middleware = OriginSecretMiddleware(ok_view)

    def get(self, headers: dict[str, str] | None = None) -> HttpResponse:
        request = self.factory.get("/wagtail-07S/login/", headers=headers)
        return self.middleware(request)

    @override_settings(REQUIRE_ORIGIN_SECRET=False, ORIGIN_SECRET="")
    def test_allows_any_request_when_not_required(self) -> None:
        self.assertEqual(self.get().status_code, 200)

    @override_settings(REQUIRE_ORIGIN_SECRET=True, ORIGIN_SECRET=SECRET)
    def test_allows_request_with_correct_secret(self) -> None:
        response = self.get({"X-Origin-Secret": SECRET})
        self.assertEqual(response.status_code, 200)

    @override_settings(REQUIRE_ORIGIN_SECRET=True, ORIGIN_SECRET=SECRET)
    def test_refuses_request_without_secret(self) -> None:
        self.assertEqual(self.get().status_code, 403)

    @override_settings(REQUIRE_ORIGIN_SECRET=True, ORIGIN_SECRET=SECRET)
    def test_refuses_request_with_wrong_secret(self) -> None:
        response = self.get({"X-Origin-Secret": SECRET + "x"})
        self.assertEqual(response.status_code, 403)

    @override_settings(REQUIRE_ORIGIN_SECRET=True, ORIGIN_SECRET="")
    def test_refuses_everything_when_secret_is_not_configured(self) -> None:
        self.assertEqual(self.get().status_code, 403)
        self.assertEqual(self.get({"X-Origin-Secret": ""}).status_code, 403)

    def test_refusal_does_not_echo_the_secret(self) -> None:
        with self.settings(REQUIRE_ORIGIN_SECRET=True, ORIGIN_SECRET=SECRET):
            response = self.get({"X-Origin-Secret": "wrong"})
        self.assertNotIn(SECRET.encode(), response.content)

    def test_is_first_in_the_middleware_list(self) -> None:
        self.assertEqual(
            settings.MIDDLEWARE[0], "malaria_observer.middleware.OriginSecretMiddleware"
        )
