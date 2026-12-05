"""Pages load their CSS, JavaScript and fonts from this site only.

The one exception is the Cloudflare Web Analytics beacon (and, in the map's
script, the OpenStreetMap tiles, which aren't in the HTML). These tests render the main
page types and fail if a page pulls anything else from another host, or carries
inline code that a Content Security Policy would have to allow.

They don't need the built files in static/dist/: the test settings use plain
static file storage, so ``{% static %}`` never checks that a file exists.
"""

from html.parser import HTMLParser
from pathlib import Path
from typing import cast
from urllib.parse import urlparse

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from wagtail.models import Site

from articles.factories import ArticleIndexPageFactory, ArticlePageFactory
from core.models import ContactPage, PrivacyPage
from datasets.factories import DatasetFactory, DatasetIndexPageFactory
from datasets.models import Dataset, DatasetPage
from explorer.factories import SampleRecordFactory
from home.models import HomePage

ALLOWED_EXTERNAL_HOSTS = {"static.cloudflareinsights.com"}
TOKEN = "0123456789abcdef0123456789abcdef"
BEACON = (
    '<script type="module" '
    'src="https://static.cloudflareinsights.com/beacon.min.js" '
    f"""data-cf-beacon='{{"token": "{TOKEN}"}}'></script>"""
)


class _AssetCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.external_hosts: list[tuple[str, str]] = []
        self.inline_scripts = 0
        self.style_elements = 0
        self.event_handlers: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        for name in attributes:
            if name.startswith("on"):
                self.event_handlers.append(f"<{tag} {name}>")
        if tag == "style":
            self.style_elements += 1
        if tag == "script":
            if attributes.get("src"):
                self._note_host(tag, attributes["src"])
            elif attributes.get("type") != "application/json":
                self.inline_scripts += 1
        # A canonical link names this site's own address, so only the links
        # that make the browser fetch or connect to something count here.
        rel = (attributes.get("rel") or "").split()
        if (
            tag == "link"
            and attributes.get("href")
            and set(rel)
            & {"stylesheet", "preload", "preconnect", "icon", "modulepreload"}
        ):
            self._note_host(tag, attributes["href"])

    def _note_host(self, tag, url):
        host = urlparse(url).netloc
        if host and host not in ALLOWED_EXTERNAL_HOSTS:
            self.external_hosts.append((tag, url))


def _collect(html: str) -> _AssetCollector:
    collector = _AssetCollector()
    collector.feed(html)
    return collector


@override_settings(CLOUDFLARE_WEB_ANALYTICS_TOKEN=TOKEN)
class NoExternalAssetsTests(TestCase):
    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome", slug="welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()

        self.urls = {"home": self.home.url, "search": reverse("search")}

        for name, page in {
            "contact": ContactPage(title="Contact"),
            "privacy": PrivacyPage(title="Privacy"),
        }.items():
            self.home.add_child(instance=page)
            page.save_revision().publish()
            self.urls[name] = page.url

        article_index = ArticleIndexPageFactory(title="Articles", parent=self.home)
        article_index.save_revision().publish()
        article = ArticlePageFactory(title="An article", parent=article_index)
        article.save_revision().publish()
        self.urls["article index"] = article_index.url
        self.urls["article"] = article.url

        dataset_index = DatasetIndexPageFactory(title="Datasets", parent=self.home)
        dataset_index.save_revision().publish()
        dataset = cast(Dataset, DatasetFactory(dataset_id="pf7", name="Pf7"))
        dataset_page = DatasetPage(title="Pf7", dataset=dataset)
        dataset_index.add_child(instance=dataset_page)
        dataset_page.save_revision().publish()
        self.urls["dataset index"] = dataset_index.url
        self.urls["dataset"] = dataset_page.url

        SampleRecordFactory(
            dataset=dataset,
            country="Ghana",
            country_latitude=6.0,
            country_longitude=-1.0,
        )
        self.urls["explorer table"] = f"{reverse('explorer_table')}?set=pf7"
        self.urls["explorer geo"] = f"{reverse('explorer_geo')}?set=pf7"

    def test_pages_load_assets_only_from_this_site(self):
        for name, url in self.urls.items():
            with self.subTest(page=name):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                assets = _collect(response.content.decode())
                self.assertEqual(assets.external_hosts, [])
                self.assertEqual(assets.style_elements, 0)
                self.assertEqual(assets.inline_scripts, 0)
                self.assertEqual(assets.event_handlers, [])

    def test_beacon_is_rendered_once_with_the_token(self):
        for name, url in self.urls.items():
            with self.subTest(page=name):
                response = self.client.get(url)
                self.assertContains(response, BEACON, count=1)
                self.assertContains(response, "cloudflareinsights", count=1)

    @override_settings(CLOUDFLARE_WEB_ANALYTICS_TOKEN="")
    def test_no_beacon_without_a_token(self):
        for name, url in self.urls.items():
            with self.subTest(page=name):
                html = self.client.get(url).content.decode()
                self.assertNotIn("cloudflareinsights", html)
                self.assertNotIn("data-cf-beacon", html)
                self.assertNotIn("beacon.min.js", html)

    def test_beacon_comes_last_in_the_body(self):
        html = self.client.get(self.urls["home"]).content.decode()
        self.assertLess(html.index("</footer>"), html.index(BEACON))
        self.assertLess(html.index(BEACON), html.index("</body>"))

    def test_cleanup_script_is_included_on_every_page(self):
        for name, url in self.urls.items():
            with self.subTest(page=name):
                self.assertContains(
                    self.client.get(url),
                    '<script defer src="/static/js/remove-old-analytics.js"></script>',
                    count=1,
                )

    def test_no_consent_banner_is_rendered(self):
        for name, url in self.urls.items():
            with self.subTest(page=name):
                html = self.client.get(url).content.decode()
                self.assertNotIn("cookieConsent", html)
                self.assertNotIn("cookie_consent", html)
                self.assertNotIn('@click="accept"', html)
                self.assertNotIn('@click="decline"', html)

    def test_no_google_analytics_in_any_page(self):
        for name, url in self.urls.items():
            with self.subTest(page=name):
                html = self.client.get(url).content.decode()
                self.assertNotIn("googletagmanager.com", html)
                self.assertNotIn("google-analytics.com", html)
                self.assertNotIn("gtag(", html)

    def test_not_found_page_loads_only_local_assets(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        assets = _collect(response.content.decode())
        self.assertEqual(assets.external_hosts, [])
        self.assertEqual(assets.inline_scripts, 0)

    def test_map_page_loads_leaflet_from_static_files(self):
        response = self.client.get(self.urls["explorer geo"])
        self.assertContains(response, "dist/vendor/leaflet/leaflet.js")
        self.assertContains(response, "dist/vendor/leaflet/leaflet.css")
        self.assertContains(response, 'class="h-[600px]')


class SourceStylesheetTests(SimpleTestCase):
    def test_source_stylesheet_has_no_external_urls(self):
        css = (Path(settings.BASE_DIR) / "assets" / "css" / "site.css").read_text()
        self.assertNotIn("http://", css)
        self.assertNotIn("https://", css)
