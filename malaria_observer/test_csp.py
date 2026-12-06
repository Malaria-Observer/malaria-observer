"""Tests for the Content Security Policy and the Permissions-Policy.

Every environment enforces the policy. The staging and production modules are
loaded in subprocesses (see test_settings.py).
"""

from typing import Any, cast

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest, HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from wagtail.models import Page, Site
from wagtail.test.utils import WagtailPageTestCase
from wagtail.test.utils.form_data import nested_form_data, streamfield

from articles.factories import (
    ArticleIndexPageFactory,
    ArticlePageFactory,
    PersonFactory,
)
from datasets.factories import DatasetFactory, DatasetIndexPageFactory
from datasets.models import Dataset, DatasetPage
from home.models import HomePage
from malaria_observer.middleware import PermissionsPolicyMiddleware
from malaria_observer.test_settings import DEPLOYED_MODULES, load_settings

BUCKET_IMG_SOURCE = "https://storage.googleapis.com/dummy-bucket/"


def directives(header: str) -> dict[str, list[str]]:
    parsed: dict[str, list[str]] = {}
    for part in header.split(";"):
        name, *sources = part.split()
        parsed[name] = sources
    return parsed


class EnforcedPolicyTests(TestCase):
    def test_public_page_has_the_enforced_policy(self) -> None:
        response = self.client.get(reverse("robots_txt"))
        self.assertIn("Content-Security-Policy", response.headers)
        self.assertNotIn("Content-Security-Policy-Report-Only", response.headers)

        policy = directives(response.headers["Content-Security-Policy"])
        self.assertEqual(policy["default-src"], ["'self'"])
        self.assertEqual(
            policy["script-src"], ["'self'", "https://static.cloudflareinsights.com"]
        )
        self.assertEqual(policy["style-src"], ["'self'"])
        self.assertEqual(policy["font-src"], ["'self'"])
        self.assertEqual(
            policy["img-src"], ["'self'", "https://tile.openstreetmap.org"]
        )
        self.assertEqual(
            policy["connect-src"], ["'self'", "https://cloudflareinsights.com"]
        )
        self.assertEqual(policy["object-src"], ["'none'"])
        self.assertEqual(policy["base-uri"], ["'self'"])
        self.assertEqual(policy["form-action"], ["'self'"])
        self.assertEqual(policy["frame-ancestors"], ["'none'"])

    def test_policy_has_no_unsafe_sources_or_nonce(self) -> None:
        header = self.client.get(reverse("robots_txt")).headers[
            "Content-Security-Policy"
        ]
        self.assertNotIn("unsafe-inline", header)
        self.assertNotIn("unsafe-eval", header)
        self.assertNotIn("nonce-", header)

    def test_policy_does_not_allow_the_whole_storage_host(self) -> None:
        header = self.client.get(reverse("robots_txt")).headers[
            "Content-Security-Policy"
        ]
        self.assertNotIn("storage.googleapis.com", header)

    def test_policy_has_no_google_host(self) -> None:
        header = self.client.get(reverse("robots_txt")).headers[
            "Content-Security-Policy"
        ]
        self.assertNotIn("google", header)
        self.assertNotIn("gstatic", header)


@pytest.fixture(params=sorted(DEPLOYED_MODULES))
def deployed(request: pytest.FixtureRequest) -> dict[str, Any]:
    return load_settings(request.param)


def test_deployed_settings_enforce_the_policy_and_do_not_only_report(
    deployed: dict[str, Any],
) -> None:
    policy = deployed["SECURE_CSP"]
    assert policy
    assert not deployed["SECURE_CSP_REPORT_ONLY"]
    assert set(policy) == set(deployed["BASE_SITE_CSP"])
    assert policy["frame-ancestors"] == ["'none'"]


def test_deployed_policy_differs_from_base_only_in_img_src(
    deployed: dict[str, Any],
) -> None:
    # Base's policy is the one the enforced-policy tests above check in detail
    # (no unsafe sources, no nonces), so the deployed one inherits those checks.
    base = deployed["BASE_SITE_CSP"]
    policy = deployed["SECURE_CSP"]
    for directive, sources in base.items():
        if directive != "img-src":
            assert policy[directive] == sources, directive


def test_deployed_settings_allow_only_the_media_bucket_path_for_images(
    deployed: dict[str, Any],
) -> None:
    img_src = deployed["SECURE_CSP"]["img-src"]
    assert img_src == [*deployed["BASE_SITE_CSP"]["img-src"], BUCKET_IMG_SOURCE]
    assert "https://storage.googleapis.com" not in img_src
    # Base's policy, shared by dev and test, must not gain the bucket.
    assert BUCKET_IMG_SOURCE not in deployed["BASE_SITE_CSP"]["img-src"]


def test_deployed_settings_allow_the_analytics_beacon_and_no_other_google_host(
    deployed: dict[str, Any],
) -> None:
    policy = deployed["SECURE_CSP"]
    assert policy["script-src"] == [
        "'self'",
        "https://static.cloudflareinsights.com",
    ]
    assert policy["connect-src"] == ["'self'", "https://cloudflareinsights.com"]
    # The only Google source is the media bucket path, in img-src.
    google_sources = [
        source
        for sources in policy.values()
        for source in sources
        if "google" in source or "gstatic" in source
    ]
    assert google_sources == [BUCKET_IMG_SOURCE]


def test_test_process_policy_has_no_bucket() -> None:
    assert BUCKET_IMG_SOURCE not in cast(list[str], settings.SECURE_CSP["img-src"])
    assert not settings.SECURE_CSP_REPORT_ONLY


class AdminPolicyTests(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_superuser(
            username="admin", email="admin@example.com", password="password"
        )
        self.client.force_login(user)

    def test_wagtail_admin_has_no_site_policy(self) -> None:
        response = self.client.get(reverse("wagtailadmin_home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Content-Security-Policy", response.headers)
        self.assertNotIn("Content-Security-Policy-Report-Only", response.headers)

    @override_settings(
        CLOUDFLARE_WEB_ANALYTICS_TOKEN="0123456789abcdef0123456789abcdef"
    )
    def test_admin_pages_have_no_analytics_beacon(self) -> None:
        for url in (reverse("wagtailadmin_home"), "/django-07S/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "cloudflareinsights")

    def test_django_admin_has_no_site_policy(self) -> None:
        response = self.client.get("/django-07S/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Content-Security-Policy", response.headers)

    def test_admin_paths_come_from_the_settings(self) -> None:
        self.assertEqual(
            reverse("wagtailadmin_home"), f"/{settings.WAGTAIL_ADMIN_PATH}"
        )
        self.assertEqual(reverse("admin:index"), f"/{settings.DJANGO_ADMIN_PATH}")

    @override_settings(SECURE_CSP={}, SECURE_CSP_REPORT_ONLY=settings.SITE_CSP)
    def test_admin_has_no_report_only_policy_either(self) -> None:
        response = self.client.get(reverse("wagtailadmin_home"))
        self.assertNotIn("Content-Security-Policy-Report-Only", response.headers)


class PreviewPolicyTests(WagtailPageTestCase):
    def setUp(self) -> None:
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome", slug="welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()
        self.login()

    def preview(self, page: Page, data: dict[str, Any]) -> HttpResponse:
        url = reverse("wagtailadmin_pages:preview_on_edit", args=[page.pk])
        response = self.client.post(url, nested_form_data(data))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["is_valid"], True)
        return cast(HttpResponse, self.client.get(url))

    def assert_preview_policy(self, response: HttpResponse) -> None:
        self.assertEqual(response.status_code, 200)
        policy = directives(response.headers["Content-Security-Policy"])
        self.assertEqual(policy["frame-ancestors"], ["'self'"])
        self.assertEqual(policy["script-src"][0], "'self'")
        self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")

    def test_article_preview_can_be_framed_by_the_admin(self) -> None:
        index = ArticleIndexPageFactory(title="Articles", parent=self.home)
        article = ArticlePageFactory(title="An article", parent=index)
        person = PersonFactory(name="Pia Preview")
        response = self.preview(
            article,
            {
                "title": "An article",
                "slug": article.slug,
                "body": streamfield([("markdown", "Preview **body**")]),
                "summary": streamfield([]),
                "ai_involvement": "none",
                # One credit that isn't saved yet: the preview must show it.
                "credits-TOTAL_FORMS": "1",
                "credits-INITIAL_FORMS": "0",
                "credits-MIN_NUM_FORMS": "0",
                "credits-MAX_NUM_FORMS": "1000",
                "credits-0-id": "",
                "credits-0-ORDER": "1",
                "credits-0-DELETE": "",
                "credits-0-person": str(person.pk),  # type: ignore[attr-defined]
                "credits-0-role": "author",
            },
        )
        self.assert_preview_policy(response)
        self.assertContains(response, "<strong>body</strong>")
        self.assertContains(response, "Pia Preview")

    def test_dataset_page_preview_can_be_framed_by_the_admin(self) -> None:
        index = DatasetIndexPageFactory(title="Datasets", parent=self.home)
        dataset = cast(Dataset, DatasetFactory(dataset_id="pf7", name="Pf7"))
        page = DatasetPage(title="Pf7", dataset=dataset)
        index.add_child(instance=page)
        response = self.preview(
            page,
            {
                "title": "Pf7",
                "slug": "pf7",
                "dataset": dataset.pk,
                "body": streamfield([("markdown", "Preview **body**")]),
                "summary": streamfield([]),
            },
        )
        self.assert_preview_policy(response)
        self.assertContains(response, "<strong>body</strong>")

    @override_settings(
        CLOUDFLARE_WEB_ANALYTICS_TOKEN="0123456789abcdef0123456789abcdef"
    )
    def test_preview_has_no_analytics_beacon(self) -> None:
        # The same page, viewed normally, does have the beacon.
        self.assertContains(self.client.get(self.home.url), "cloudflareinsights")
        response = self.preview(
            self.home,
            {
                "title": "Welcome",
                "slug": "welcome",
                "body": streamfield([("markdown", "Preview")]),
            },
        )
        self.assertNotContains(response, "cloudflareinsights")

    @override_settings(SECURE_CSP={}, SECURE_CSP_REPORT_ONLY=settings.SITE_CSP)
    def test_report_only_preview_policy_can_be_framed_too(self) -> None:
        response = self.preview(
            self.home,
            {
                "title": "Welcome",
                "slug": "welcome",
                "body": streamfield([("markdown", "Preview")]),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Content-Security-Policy", response.headers)
        policy = directives(response.headers["Content-Security-Policy-Report-Only"])
        self.assertEqual(policy["frame-ancestors"], ["'self'"])


class PermissionsPolicyTests(TestCase):
    def test_pages_send_the_permissions_policy(self) -> None:
        root = Site.objects.get(is_default_site=True).root_page
        home = HomePage(title="Welcome", slug="welcome")
        root.add_child(instance=home)
        home.save_revision().publish()

        for url in (home.url, reverse("search"), "/no-such-page/"):
            with self.subTest(url=url):
                header = self.client.get(url).headers["Permissions-Policy"]
                features = dict(item.split("=") for item in header.split(", "))
                self.assertEqual(features["fullscreen"], "(self)")
                self.assertEqual(features["camera"], "()")
                self.assertEqual(features["geolocation"], "()")
                self.assertEqual(features["microphone"], "()")
                self.assertEqual(features["payment"], "()")
                disabled = {k for k, v in features.items() if v == "()"}
                self.assertEqual(set(features) - disabled, {"fullscreen"})

    def test_an_existing_header_is_kept(self) -> None:
        def view(request: HttpRequest) -> HttpResponse:
            return HttpResponse(headers={"Permissions-Policy": "camera=(self)"})

        response = PermissionsPolicyMiddleware(view)(RequestFactory().get("/"))
        self.assertEqual(response.headers["Permissions-Policy"], "camera=(self)")
