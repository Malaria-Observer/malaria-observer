from typing import cast

from django.conf import settings
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from wagtail.models import Site
from wagtail.rich_text import RichText
from wagtail.test.utils import WagtailPageTestCase
from wagtail.test.utils.form_data import nested_form_data, streamfield

from core.markdown import render_markdown
from core.models import ContactPage
from core.templatetags.core_extras import canonical_url
from datasets.factories import DatasetIndexPageFactory
from datasets.models import DatasetIndexPage
from home.models import HomePage


class ContactPageTests(WagtailPageTestCase):
    def test_contact_page_renders_body(self):
        root = Site.objects.get(is_default_site=True).root_page
        home = HomePage(title="Welcome")
        root.add_child(instance=home)
        home.save_revision().publish()

        contact = ContactPage(
            title="Contact", body=[("paragraph", RichText("<p>Get in touch.</p>"))]
        )
        home.add_child(instance=contact)
        contact.save_revision().publish()

        response = self.client.get(contact.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Get in touch.")

    def test_contact_page_can_be_created_under_home_page(self):
        home = HomePage(title="Welcome")
        Site.objects.get(is_default_site=True).root_page.add_child(instance=home)
        self.assertTrue(ContactPage.can_create_at(home))

    def test_contact_page_cannot_be_created_under_dataset_index_page(self):
        home = HomePage(title="Welcome")
        Site.objects.get(is_default_site=True).root_page.add_child(instance=home)
        index = cast(
            "DatasetIndexPage",
            DatasetIndexPageFactory(title="Datasets", parent=home),
        )
        self.assertFalse(ContactPage.can_create_at(index))


class NavigationTests(TestCase):
    def setUp(self):
        self.root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome")
        self.root.add_child(instance=self.home)
        self.home.save_revision().publish()

    def test_nav_shows_home_link(self):
        response = self.client.get(self.home.url)
        self.assertContains(response, 'href="/"')

    def test_nav_hides_datasets_link_when_no_index_page_exists(self):
        response = self.client.get(self.home.url)
        self.assertNotContains(response, ">Datasets<")

    def test_nav_shows_datasets_link_when_index_page_exists(self):
        index = cast(
            "DatasetIndexPage",
            DatasetIndexPageFactory(title="Datasets", parent=self.home),
        )
        index.save_revision().publish()

        response = self.client.get(self.home.url)
        self.assertContains(response, 'href="' + index.url + '"')

    def test_nav_hides_contact_link_when_no_contact_page_exists(self):
        response = self.client.get(self.home.url)
        self.assertNotContains(response, ">Contact<")

    def test_nav_shows_contact_link_when_contact_page_exists(self):
        contact = ContactPage(title="Contact")
        self.home.add_child(instance=contact)
        contact.save_revision().publish()

        response = self.client.get(self.home.url)
        self.assertContains(response, 'href="' + contact.url + '"')

    def test_footer_shows_copyright(self):
        response = self.client.get(self.home.url)
        self.assertContains(response, "Malaria Observer")

    def test_header_links_to_search_in_the_row_and_the_phone_menu(self):
        html = self.client.get(self.home.url).content.decode()
        header = html[html.index("<nav") : html.index("</nav>")]
        self.assertEqual(header.count('href="/search/"'), 2)
        # The footer keeps its own link.
        self.assertIn('href="/search/"', html[html.index("<footer") :])


class PageTitleTests(TestCase):
    def setUp(self):
        self.root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome")
        self.root.add_child(instance=self.home)
        self.home.save_revision().publish()

    def test_a_normal_page_title_ends_with_the_site_name(self):
        contact = ContactPage(title="Contact")
        self.home.add_child(instance=contact)
        contact.save_revision().publish()

        response = self.client.get(contact.url)
        self.assertContains(response, "<title>Contact | Malaria Observer</title>")

    def test_the_seo_title_replaces_the_page_title(self):
        contact = ContactPage(title="Contact", seo_title="Get in touch")
        self.home.add_child(instance=contact)
        contact.save_revision().publish()

        response = self.client.get(contact.url)
        self.assertContains(response, "<title>Get in touch | Malaria Observer</title>")

    def test_the_home_page_title_is_just_the_site_name(self):
        response = self.client.get(self.home.url)
        self.assertContains(response, "<title>Malaria Observer</title>")


class NotFoundPageTests(TestCase):
    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        home = HomePage(title="Welcome")
        root.add_child(instance=home)
        home.save_revision().publish()
        contact = ContactPage(title="Contact")
        home.add_child(instance=contact)
        contact.save_revision().publish()
        self.contact = contact

    def test_unknown_address_returns_404_on_the_site_layout(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(
            response,
            "<title>Page not found | Malaria Observer</title>",
            status_code=404,
        )
        self.assertContains(response, "<h1", status_code=404)
        self.assertContains(response, "Page not found</h1>", status_code=404)
        # The site header is there, with its links.
        self.assertContains(
            response, 'href="' + self.contact.url + '"', status_code=404
        )
        self.assertContains(response, 'href="/search/"', status_code=404)

    def test_404_is_noindex_with_no_canonical_link_or_userbar(self):
        html = self.client.get("/no-such-page/").content.decode()
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertNotIn('rel="canonical"', html)
        self.assertNotIn("wagtailuserbar", html)


class ServerErrorPageTests(SimpleTestCase):
    def test_500_is_standalone_with_no_template_tags(self):
        source = (settings.BASE_DIR / "malaria_observer/templates/500.html").read_text()
        self.assertNotIn("{%", source)
        self.assertNotIn("{{", source)

    def test_500_title(self):
        html = render_to_string("500.html")
        self.assertIn("<title>Server error | Malaria Observer</title>", html)


class FooterVersionTests(TestCase):
    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome", slug="welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()

    @override_settings(APP_VERSION="v1.4.0+2/31fc1c7")
    def test_footer_shows_the_version_after_the_copyright(self):
        response = self.client.get(self.home.url)
        self.assertContains(
            response, "Malaria Observer &middot; Version 1.4.0+2/31fc1c7</p>"
        )
        self.assertNotContains(response, "v1.4.0")

    @override_settings(APP_VERSION="31fc1c7")
    def test_footer_shows_a_bare_commit_unchanged(self):
        response = self.client.get(self.home.url)
        self.assertContains(response, "Malaria Observer &middot; Version 31fc1c7</p>")

    @override_settings(APP_VERSION="")
    def test_footer_shows_no_version_when_unset(self):
        response = self.client.get(self.home.url)
        self.assertNotContains(response, "Version")
        # The copyright is still there, with nothing added after it.
        self.assertContains(response, "Malaria Observer</p>")


class RobotsTxtTests(TestCase):
    def test_serves_plain_text(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")

    def test_allows_site_and_disallows_explorer_and_search(self):
        lines = self.client.get("/robots.txt").content.decode().splitlines()
        self.assertIn("User-agent: *", lines)
        self.assertIn("Allow: /", lines)
        self.assertIn("Disallow: /explorer/", lines)
        self.assertIn("Disallow: /search/", lines)

    def test_points_to_the_sitemap(self):
        lines = self.client.get("/robots.txt").content.decode().splitlines()
        self.assertIn("Sitemap: https://malaria.observer/sitemap.xml", lines)

    def test_does_not_list_admin_paths(self):
        body = self.client.get("/robots.txt").content.decode()
        self.assertNotIn("admin", body)
        self.assertNotIn("wagtail-07S", body)
        self.assertNotIn("django-07S", body)


class SitemapTests(TestCase):
    def setUp(self):
        self.root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome", slug="welcome")
        self.root.add_child(instance=self.home)
        self.home.save_revision().publish()

    def test_lists_live_pages(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/welcome/</loc>")

    def test_leaves_out_draft_pages(self):
        draft = ContactPage(title="Contact", slug="contact-draft", live=False)
        self.home.add_child(instance=draft)

        response = self.client.get("/sitemap.xml")
        self.assertNotContains(response, "contact-draft")

    def test_has_no_explorer_or_search_addresses(self):
        content = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("/explorer/", content)
        self.assertNotIn("/search/", content)


class CanonicalLinkTests(TestCase):
    def setUp(self):
        self.root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome", slug="welcome")
        self.root.add_child(instance=self.home)
        self.home.save_revision().publish()

    def set_site_hostname(self, hostname, port=443):
        site = Site.objects.get(is_default_site=True)
        site.hostname = hostname
        site.port = port
        site.save()

    def test_page_canonical_comes_from_the_site_hostname_not_the_request(self):
        self.set_site_hostname("malaria.observer")
        # The test client's request host is "testserver".
        response = self.client.get("/welcome/?utm_source=x")
        self.assertContains(
            response,
            '<link rel="canonical" href="https://malaria.observer/welcome/">',
            html=True,
        )

    def test_canonical_tag_for_a_non_page_uses_site_and_path_without_query(self):
        self.set_site_hostname("malaria.observer")
        request = RequestFactory().get("/some/path/?a=1")
        self.assertEqual(
            canonical_url({"request": request}),
            "https://malaria.observer/some/path/",
        )


class MarkdownSanitisationTests(SimpleTestCase):
    def test_empty_value_renders_as_empty_string(self):
        self.assertEqual(render_markdown(""), "")
        self.assertEqual(render_markdown(None), "")

    def test_script_tag_and_its_content_are_removed(self):
        html = render_markdown("Hello\n\n<script>alert(1)</script>\n\nWorld")
        self.assertNotIn("<script", html)
        self.assertNotIn("alert(1)", html)
        self.assertIn("Hello", html)
        self.assertIn("World", html)

    def test_iframe_is_removed(self):
        html = render_markdown('<iframe src="https://example.com/x"></iframe>')
        self.assertNotIn("<iframe", html)

    def test_event_handler_attributes_are_removed(self):
        html = render_markdown('<img src="x.png" alt="a" onerror="alert(1)">')
        self.assertIn("<img", html)
        self.assertIn('src="x.png"', html)
        self.assertNotIn("onerror", html)
        self.assertNotIn("alert", html)

    def test_javascript_links_are_removed(self):
        html = render_markdown("[click](javascript:alert(1))")
        self.assertNotIn("javascript:", html)
        self.assertIn("click", html)

    def test_javascript_links_in_raw_html_are_removed(self):
        html = render_markdown('<a href="javascript:alert(1)">click</a>')
        self.assertNotIn("javascript:", html)

    def test_style_attributes_are_removed(self):
        html = render_markdown(
            '<p style="position:fixed;top:0">x</p>\n\n'
            '<table><tr><td style="color:red;text-align:center" align="center">y</td></tr></table>'
        )
        self.assertNotIn("style", html)
        self.assertNotIn("position", html)
        self.assertNotIn("color", html)
        self.assertIn('<td align="center">y</td>', html)

    def test_table_survives_with_alignment(self):
        html = render_markdown("| a | b |\n|:--|--:|\n| 1 | 2 |")
        self.assertIn("<table>", html)
        self.assertIn("<thead>", html)
        self.assertIn('<th align="left">a</th>', html)
        self.assertIn('<td align="right">2</td>', html)
        self.assertNotIn("style", html)

    def test_fenced_code_block_survives(self):
        html = render_markdown("```python\nprint(1 < 2)\n```")
        self.assertIn('<pre><code class="language-python">', html)
        self.assertIn("print(1 &lt; 2)", html)

    def test_footnote_survives_with_its_links(self):
        html = render_markdown("Text[^1]\n\n[^1]: The note.")
        self.assertIn('<sup id="fnref:1">', html)
        self.assertIn('href="#fn:1"', html)
        self.assertIn('<li id="fn:1">', html)
        self.assertIn('href="#fnref:1"', html)
        self.assertIn("The note.", html)

    def test_abbreviation_and_definition_list_survive(self):
        html = render_markdown(
            "The HTML spec.\n\n*[HTML]: Hyper Text\n\nTerm\n:   Meaning"
        )
        self.assertIn('<abbr title="Hyper Text">HTML</abbr>', html)
        self.assertIn("<dl>", html)
        self.assertIn("<dt>Term</dt>", html)
        self.assertIn("<dd>Meaning</dd>", html)

    def test_headings_lists_and_images_survive(self):
        html = render_markdown("# Title\n\n- one\n- two\n\n![alt text](/pic.png)")
        self.assertIn("<h1>Title</h1>", html)
        self.assertIn("<li>one</li>", html)
        self.assertIn('<img alt="alt text" src="/pic.png">', html)

    def test_external_links_open_in_a_new_tab_without_opener(self):
        html = render_markdown("[site](https://example.com/page?a=1&b=2)")
        self.assertIn(
            '<a href="https://example.com/page?a=1&amp;b=2" target="_blank" '
            'rel="noopener noreferrer">site</a>',
            html,
        )

    def test_internal_and_fragment_links_are_left_alone(self):
        html = render_markdown("[home](/datasets/) and [top](#top)")
        self.assertIn('<a href="/datasets/">home</a>', html)
        self.assertIn('<a href="#top">top</a>', html)
        self.assertNotIn("_blank", html)


class FramingTests(WagtailPageTestCase):
    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome", slug="welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()

    def test_public_pages_cannot_be_framed(self):
        response = self.client.get("/welcome/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_page_preview_can_still_be_framed_by_the_admin(self):
        self.login()
        url = reverse("wagtailadmin_pages:preview_on_edit", args=[self.home.pk])
        form_data = nested_form_data(
            {
                "title": "Welcome",
                "slug": "welcome",
                "body": streamfield([("markdown", "Preview **body** text")]),
            }
        )

        response = self.client.post(url, form_data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["is_valid"], True)

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(response, "<strong>body</strong>")

    @override_settings(REQUIRE_ORIGIN_SECRET=True, ORIGIN_SECRET="preview-secret")
    def test_page_preview_works_when_origin_secret_is_required(self):
        self.login()
        url = reverse("wagtailadmin_pages:preview_on_edit", args=[self.home.pk])
        headers = {"X-Origin-Secret": "preview-secret"}
        form_data = nested_form_data(
            {
                "title": "Welcome",
                "slug": "welcome",
                "body": streamfield([("markdown", "Preview **body** text")]),
            }
        )

        response = self.client.post(url, form_data, headers=headers)
        self.assertEqual(response.status_code, 200)

        response = self.client.get(url, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<strong>body</strong>")

        # Without the header the real request is still refused.
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)
