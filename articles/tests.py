import html
import re
from datetime import UTC, date, datetime
from typing import cast

from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from wagtail.models import Page, Site
from wagtail.rich_text import RichText
from wagtail.test.utils import WagtailPageTestCase

from home.models import HomePage

from .factories import ArticleIndexPageFactory, ArticlePageFactory, PersonFactory
from .models import ArticleCredit, ArticleIndexPage, ArticlePage, Person

# A made-up tool name: the code and tests never name a real one.
TOOL = "Quillmate 3"
Role = ArticleCredit.Role
AI = ArticlePage.AIInvolvement


def page_text(response) -> str:
    """The visible text of a response, with tags removed and spaces collapsed.

    Inline tags (links, times) vanish without leaving a space, so a link
    followed by a full stop reads as it does on screen; every other tag
    becomes a space."""
    text = re.sub(r"</?(?:a|time|b|span)\b[^>]*>", "", response.content.decode())
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text))


class ArticleIndexPageTests(WagtailPageTestCase):
    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()

        self.index = cast(
            ArticleIndexPage,
            ArticleIndexPageFactory(title="Articles", parent=self.home),
        )
        self.index.save_revision().publish()

    def test_lists_only_published_articles(self):
        published = cast(
            ArticlePage,
            ArticlePageFactory(title="Published Article", parent=self.index),
        )
        published.save_revision().publish()

        unpublished = cast(
            ArticlePage,
            ArticlePageFactory(title="Draft Article", parent=self.index, live=False),
        )
        unpublished.save_revision()  # saved as a draft, never published

        response = self.client.get(self.index.url)
        self.assertContains(response, "Published Article")
        self.assertNotContains(response, "Draft Article")

    def test_shows_no_articles_message_when_empty(self):
        response = self.client.get(self.index.url)
        self.assertContains(response, "No articles have been published yet.")

    def test_summary_renders_as_formatted_html_not_raw_markup(self):
        article = cast(
            ArticlePage,
            ArticlePageFactory(
                title="Formatted Article",
                parent=self.index,
                summary=[("paragraph", RichText("<p>A rich summary.</p>"))],
            ),
        )
        article.save_revision().publish()

        response = self.client.get(self.index.url)
        self.assertContains(response, "<p>A rich summary.</p>", html=True)
        self.assertNotContains(response, "data-block-key")


class ArticlePageTests(WagtailPageTestCase):
    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()

        self.index = cast(
            ArticleIndexPage,
            ArticleIndexPageFactory(title="Articles", parent=self.home),
        )
        self.index.save_revision().publish()

    def test_article_page_renders_body(self):
        article = cast(
            ArticlePage,
            ArticlePageFactory(
                title="My Article",
                parent=self.index,
                body=[("paragraph", RichText("<p>Article body text.</p>"))],
            ),
        )
        article.save_revision().publish()

        response = self.client.get(article.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Article body text.")

    def test_article_page_does_not_show_summary_on_its_own_page(self):
        article = cast(
            ArticlePage,
            ArticlePageFactory(
                title="My Article",
                parent=self.index,
                summary=[
                    (
                        "paragraph",
                        RichText("<p>Summary text that should not appear here.</p>"),
                    )
                ],
            ),
        )
        article.save_revision().publish()

        response = self.client.get(article.url)
        self.assertNotContains(response, "Summary text that should not appear here.")

    def test_article_page_cannot_be_created_at_home(self):
        self.assertFalse(ArticlePage.can_create_at(self.home))

    def test_article_page_can_be_created_under_article_index(self):
        self.assertTrue(ArticlePage.can_create_at(self.index))


class NavigationArticlesLinkTests(WagtailPageTestCase):
    def test_nav_hides_articles_link_when_no_index_exists(self):
        root = Site.objects.get(is_default_site=True).root_page
        home = HomePage(title="Welcome")
        root.add_child(instance=home)
        home.save_revision().publish()

        response = self.client.get(home.url)
        self.assertNotContains(response, ">Articles<")

    def test_nav_shows_articles_link_when_index_exists(self):
        root = Site.objects.get(is_default_site=True).root_page
        home = HomePage(title="Welcome")
        root.add_child(instance=home)
        home.save_revision().publish()

        index = cast(
            ArticleIndexPage,
            ArticleIndexPageFactory(title="Articles", parent=home),
        )
        index.save_revision().publish()

        response = self.client.get(home.url)
        self.assertContains(response, 'href="' + index.url + '"')


class ArticleCreditTestCase(WagtailPageTestCase):
    """Shared setup: a home page, an article index and a way to publish
    an article with credits."""

    def setUp(self):
        root = Site.objects.get(is_default_site=True).root_page
        self.home = HomePage(title="Welcome")
        root.add_child(instance=self.home)
        self.home.save_revision().publish()

        self.index = cast(
            ArticleIndexPage,
            ArticleIndexPageFactory(title="Articles", parent=self.home),
        )
        self.index.save_revision().publish()

    def make_article(self, title="My Article", credits=(), publish=True, **fields):
        article = cast(
            ArticlePage,
            ArticlePageFactory(title=title, parent=self.index, **fields),
        )
        for order, (person, role) in enumerate(credits):
            article.credits.add(
                ArticleCredit(person=person, role=role, sort_order=order)
            )
        if publish:
            article.save_revision().publish()
        else:
            article.save_revision()
        return article

    def get_text(self, article) -> str:
        response = self.client.get(article.url)
        self.assertEqual(response.status_code, 200)
        return page_text(response)


class ArticleCreditsTests(ArticleCreditTestCase):
    def test_credits_follow_admin_order_and_are_grouped_by_role(self):
        # Entered out of alphabetical order and mixed across roles, so a
        # pass can't come from sorting by name or by role.
        zed = PersonFactory(name="Zed Writer")
        amy = PersonFactory(name="Amy Writer")
        mo = PersonFactory(name="Mo Writer")
        ed = PersonFactory(name="Ed Itor")
        article = self.make_article(
            credits=[
                (zed, Role.AUTHOR),
                (ed, Role.EDITOR),
                (amy, Role.AUTHOR),
                (mo, Role.AUTHOR),
            ]
        )

        text = self.get_text(article)
        self.assertIn("By Zed Writer, Amy Writer and Mo Writer", text)
        self.assertIn("Edited by Ed Itor", text)
        self.assertLess(text.index("By Zed Writer"), text.index("Edited by Ed Itor"))

    def test_two_authors_are_joined_with_and(self):
        a = PersonFactory(name="Ann")
        b = PersonFactory(name="Bob")
        article = self.make_article(credits=[(a, Role.AUTHOR), (b, Role.AUTHOR)])

        self.assertIn("By Ann and Bob", self.get_text(article))

    def test_roles_with_nobody_are_left_out(self):
        article = self.make_article(credits=[(PersonFactory(), Role.AUTHOR)])

        text = self.get_text(article)
        self.assertNotIn("Edited by", text)
        self.assertNotIn("Reviewed by", text)

    def test_no_credits_shows_no_byline(self):
        text = self.get_text(self.make_article())

        self.assertNotIn("By ", text)
        self.assertNotIn("Edited by", text)
        self.assertNotIn("Reviewed by", text)

    def test_a_name_links_only_when_the_person_has_a_url(self):
        linked = PersonFactory(name="Linked Person", url="https://example.org/linked")
        plain = PersonFactory(name="Plain Person")
        article = self.make_article(
            credits=[(linked, Role.AUTHOR), (plain, Role.AUTHOR)]
        )

        content = self.client.get(article.url).content.decode()
        self.assertRegex(
            content, r'<a href="https://example.org/linked"[^>]*>Linked Person</a>'
        )
        self.assertIn("Plain Person", content)
        self.assertNotRegex(content, r"<a [^>]*>Plain Person</a>")

    def test_affiliation_follows_the_name_for_every_role(self):
        author = PersonFactory(name="Ann", affiliation="Univ X")
        editor = PersonFactory(name="Ed", affiliation="Press Y")
        reviewer = PersonFactory(
            name="Rae", affiliation="Institute Z", url="https://example.org/rae"
        )
        nobody = PersonFactory(name="Nia")
        article = self.make_article(
            credits=[
                (author, Role.AUTHOR),
                (nobody, Role.AUTHOR),
                (editor, Role.EDITOR),
                (reviewer, Role.REVIEWER),
            ]
        )

        text = self.get_text(article)
        self.assertIn("By Ann (Univ X) and Nia", text)
        self.assertNotIn("Nia (", text)
        self.assertIn("Edited by Ed (Press Y)", text)
        self.assertIn("Reviewed by Rae (Institute Z)", text)
        # The affiliation is plain text beside the link, not part of it.
        content = self.client.get(article.url).content.decode()
        self.assertRegex(content, r">Rae</a> \(Institute Z\)")

    def test_credits_and_dates_share_one_line(self):
        ann = PersonFactory(name="Ann")
        ed = PersonFactory(name="Ed")
        article = self.make_article(
            credits=[(ann, Role.AUTHOR), (ed, Role.EDITOR)],
            published_date=date(2026, 12, 6),
            updated_date=date(2026, 12, 10),
        )

        response = self.client.get(article.url)
        self.assertIn(
            "By Ann · Edited by Ed · Published 6 December 2026 · "
            "Updated 10 December 2026",
            page_text(response),
        )
        self.assertContains(response, 'class="byline"', count=1)

    def test_dates_without_credits_have_no_leading_separator(self):
        article = self.make_article(published_date=date(2026, 12, 6))

        text = self.get_text(article)
        self.assertIn("Published 6 December 2026", text)
        self.assertNotIn("· Published", text)

    def test_credits_without_dates_have_no_trailing_separator(self):
        draft = self.make_article(
            title="Draft",
            live=False,
            publish=False,
            credits=[(PersonFactory(name="Ed"), Role.EDITOR)],
        )

        text = page_text(draft.make_preview_request())
        self.assertIn("Edited by Ed", text)
        self.assertNotIn("Edited by Ed ·", text)

    def test_no_credits_or_dates_shows_no_byline(self):
        draft = self.make_article(title="Draft", live=False, publish=False)

        response = draft.make_preview_request()
        self.assertNotContains(response, 'class="byline"')

    def test_a_credited_person_cannot_be_deleted(self):
        person = cast(Person, PersonFactory())
        self.make_article(credits=[(person, Role.AUTHOR)])

        with self.assertRaises(ProtectedError):
            person.delete()
        self.assertTrue(Person.objects.filter(pk=person.pk).exists())

    def test_an_uncredited_person_can_be_deleted(self):
        person = cast(Person, PersonFactory())
        person.delete()
        self.assertFalse(Person.objects.filter(pk=person.pk).exists())

    def test_people_are_found_by_name_in_the_search_index(self):
        fields = {f.field_name for f in Person.get_search_fields()}
        self.assertIn("name", fields)
        self.assertNotIn("url", fields)


class ArticleAIDisclosureTests(ArticleCreditTestCase):
    def test_existing_style_articles_default_to_no_ai(self):
        article = self.make_article()

        self.assertEqual(article.ai_involvement, AI.NONE)
        text = self.get_text(article)
        self.assertNotIn("AI", text.replace("AI involvement", ""))
        self.assertNotIn("reviewed by an expert", text)

    def test_generated_with_a_tool(self):
        reviewer = PersonFactory()
        article = self.make_article(
            ai_involvement=AI.GENERATED,
            ai_tool=TOOL,
            credits=[(reviewer, Role.REVIEWER)],
        )

        text = self.get_text(article)
        self.assertIn(f"Generated with AI ({TOOL}).", text)

    def test_assisted_with_a_tool(self):
        article = self.make_article(
            ai_involvement=AI.ASSISTED,
            ai_tool=TOOL,
            credits=[(PersonFactory(), Role.REVIEWER)],
        )

        text = self.get_text(article)
        self.assertIn(f"Written with help from AI ({TOOL}).", text)
        self.assertNotIn("Generated with AI", text)

    def test_brackets_are_left_out_without_a_tool(self):
        for level, sentence in (
            (AI.GENERATED, "Generated with AI."),
            (AI.ASSISTED, "Written with help from AI."),
        ):
            with self.subTest(level=level):
                article = self.make_article(
                    title=f"Article {level}",
                    ai_involvement=level,
                    credits=[(PersonFactory(), Role.REVIEWER)],
                )
                text = self.get_text(article)
                self.assertIn(sentence, text)
                self.assertNotIn("AI (", text)

    def test_the_note_follows_the_sentence_and_is_escaped(self):
        article = self.make_article(
            ai_involvement=AI.ASSISTED,
            ai_tool=TOOL,
            ai_note="Only the <b>summary</b> was drafted; a person checked it.",
            credits=[(PersonFactory(), Role.REVIEWER)],
        )

        response = self.client.get(article.url)
        text = page_text(response)
        self.assertIn(
            f"Written with help from AI ({TOOL}). "
            "Only the <b>summary</b> was drafted; a person checked it.",
            text,
        )
        self.assertNotContains(response, "<b>summary</b>")

    def test_the_note_is_shown_without_a_tool(self):
        article = self.make_article(
            ai_involvement=AI.GENERATED,
            ai_note="Checked against the source data.",
            credits=[(PersonFactory(), Role.REVIEWER)],
        )

        self.assertIn(
            "Generated with AI. Checked against the source data.",
            self.get_text(article),
        )

    def test_no_ai_shows_no_note_even_if_a_tool_is_filled_in(self):
        article = self.make_article(ai_tool=TOOL, ai_note="Stray note.")

        text = self.get_text(article)
        self.assertNotIn(TOOL, text)
        self.assertNotIn("Stray note.", text)

    def test_review_invitation_appears_when_no_reviewer_is_credited(self):
        article = self.make_article(
            ai_involvement=AI.GENERATED,
            ai_tool=TOOL,
            credits=[(PersonFactory(), Role.AUTHOR), (PersonFactory(), Role.EDITOR)],
        )

        response = self.client.get(article.url)
        self.assertIn(
            "Not yet reviewed by an expert: if you can review it, please get in touch.",
            page_text(response),
        )
        self.assertContains(
            response, f'href="{article.error_report_mailto}"', count=2
        )  # "get in touch" and the closing "Email us"

    def test_review_invitation_disappears_when_a_reviewer_is_credited(self):
        article = self.make_article(
            ai_involvement=AI.GENERATED,
            ai_tool=TOOL,
            credits=[(PersonFactory(), Role.REVIEWER)],
        )

        text = self.get_text(article)
        self.assertNotIn("reviewed by an expert", text)
        self.assertNotIn("get in touch", text)

    def test_review_invitation_is_not_shown_for_articles_without_ai(self):
        article = self.make_article()

        self.assertNotIn("reviewed by an expert", self.get_text(article))


class ArticleDatesTests(ArticleCreditTestCase):
    def test_the_editors_published_date_wins(self):
        article = self.make_article(published_date=date(2026, 12, 6))
        Page.objects.filter(pk=article.pk).update(
            first_published_at=datetime(2025, 1, 2, 12, tzinfo=UTC)
        )

        response = self.client.get(article.url)
        self.assertIn("Published 6 December 2026", page_text(response))
        self.assertContains(
            response, '<time datetime="2026-12-06">6 December 2026</time>'
        )
        self.assertNotContains(response, "2 January 2025")

    def test_first_published_date_is_used_when_none_is_set(self):
        article = self.make_article()
        Page.objects.filter(pk=article.pk).update(
            first_published_at=datetime(2025, 1, 2, 12, tzinfo=UTC)
        )

        response = self.client.get(article.url)
        self.assertContains(
            response, '<time datetime="2025-01-02">2 January 2025</time>'
        )
        self.assertIn("Published 2 January 2025", page_text(response))

    def test_a_never_published_draft_with_no_date_shows_none(self):
        draft = self.make_article(title="Draft", live=False, publish=False)

        self.assertIsNone(draft.display_published_date)
        response = draft.make_preview_request()
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Published")
        self.assertNotContains(response, "<time")

    def test_a_draft_with_a_published_date_shows_it(self):
        draft = self.make_article(
            title="Draft", live=False, publish=False, published_date=date(2026, 3, 5)
        )

        response = draft.make_preview_request()
        self.assertContains(response, "Published")
        self.assertContains(response, '<time datetime="2026-03-05">5 March 2026</time>')

    def test_updated_date_is_shown_only_when_set(self):
        plain = self.make_article(title="Plain", published_date=date(2026, 1, 1))
        updated = self.make_article(
            title="Updated",
            published_date=date(2026, 1, 1),
            updated_date=date(2026, 6, 30),
        )

        self.assertNotIn("Updated", self.get_text(plain).replace("Updated by", ""))
        response = self.client.get(updated.url)
        self.assertIn("Updated 30 June 2026", page_text(response))
        self.assertContains(response, '<time datetime="2026-06-30">30 June 2026</time>')

    def test_the_last_published_date_is_never_shown(self):
        article = self.make_article(published_date=date(2026, 1, 1))
        Page.objects.filter(pk=article.pk).update(
            last_published_at=datetime(2024, 7, 8, 12, tzinfo=UTC)
        )

        self.assertNotIn("8 July 2024", self.get_text(article))

    def test_the_index_shows_the_published_date_under_each_title(self):
        self.make_article(title="Dated", published_date=date(2026, 12, 6))
        fallback = self.make_article(title="Fallback")
        Page.objects.filter(pk=fallback.pk).update(
            first_published_at=datetime(2025, 1, 2, 12, tzinfo=UTC)
        )

        response = self.client.get(self.index.url)
        text = page_text(response)
        self.assertIn("Dated Published 6 December 2026", text)
        self.assertIn("Fallback Published 2 January 2025", text)
        self.assertContains(response, '<time datetime="2026-12-06">', count=1)


class ArticleErrorLinkTests(ArticleCreditTestCase):
    def test_every_article_ends_with_an_error_link(self):
        article = self.make_article(title="Plain Article")

        response = self.client.get(article.url)
        self.assertIn("Spotted an error? Email us.", page_text(response))

    def test_the_subject_is_url_encoded(self):
        article = self.make_article(title="Q&A: Fever? Yes")

        expected = (
            "mailto:contact@malaria.observer"
            "?subject=Article%3A%20Q%26A%3A%20Fever%3F%20Yes"
        )
        self.assertEqual(article.error_report_mailto, expected)
        self.assertContains(self.client.get(article.url), f'href="{expected}"')

    def test_the_address_is_kept_in_one_constant(self):
        from core.constants import CONTACT_EMAIL

        article = self.make_article()
        self.assertTrue(
            article.error_report_mailto.startswith(f"mailto:{CONTACT_EMAIL}?")
        )


class MigrationDefaultsTests(TestCase):
    def test_new_fields_default_so_existing_articles_stay_valid(self):
        fields = {
            f.name: f for f in ArticlePage._meta.get_fields() if hasattr(f, "default")
        }
        self.assertEqual(fields["ai_involvement"].default, AI.NONE)
        for name in ("ai_tool", "ai_note", "published_date", "updated_date"):
            self.assertTrue(ArticlePage._meta.get_field(name).blank)


class ArticleAdminLabelTests(ArticleCreditTestCase):
    def test_ai_fields_are_labelled_with_ai_in_capitals(self):
        article = self.make_article()
        self.login()
        response = self.client.get(
            reverse("wagtailadmin_pages:edit", args=[article.pk])
        )
        self.assertEqual(response.status_code, 200)
        for label in ("AI involvement", "AI tool", "AI note"):
            self.assertContains(response, label)
        for label in ("Ai involvement", "Ai tool", "Ai note"):
            self.assertNotContains(response, label)
