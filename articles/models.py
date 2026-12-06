from datetime import date
from urllib.parse import quote

from django.db import models
from django.forms import RadioSelect
from django.utils import timezone
from modelcluster.fields import ParentalKey, ParentalManyToManyField
from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import Orderable
from wagtail.search import index
from wagtail.snippets.models import register_snippet

from core.blocks import SUMMARY_BLOCKS
from core.constants import CONTACT_EMAIL
from core.models import BasePage


@register_snippet
class Person(index.Indexed, models.Model):
    """
    Someone credited on an article. Everything here is shown publicly, so
    there is deliberately no email address or other contact detail.
    """

    name = models.CharField(max_length=255)
    affiliation = models.CharField(
        max_length=255,
        blank=True,
        help_text=(
            "Optional. Shown in brackets after the person's name, "
            "e.g. a university or institute."
        ),
    )
    url = models.URLField(
        blank=True,
        help_text="Optional. A public profile page. The person's name links to it.",
    )

    panels = [  # noqa: RUF012
        FieldPanel("name"),
        FieldPanel("affiliation"),
        FieldPanel("url"),
    ]

    search_fields = [  # noqa: RUF012
        index.SearchField("name"),
        index.AutocompleteField("name"),
    ]

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "people"

    def __str__(self) -> str:
        return self.name


class ArticleIndexPage(BasePage):
    """
    Lists published ArticlePages. Mirrors DatasetIndexPage's pattern:
    only live children are shown, and creating an ArticlePage doesn't
    make it appear here until it's actually published.
    """

    subpage_types = ["articles.ArticlePage"]  # noqa: RUF012
    is_creatable = True


class ArticlePage(BasePage):
    """
    A single editorial article. Uses BasePage's `body` StreamField for
    the body content, plus a short `summary` field (shown on the index
    listing), mirroring DatasetPage's summary/body split.

    Also carries who is credited (see ArticleCredit), the dates readers
    see, and how much AI was involved in writing it.
    """

    class AIInvolvement(models.TextChoices):
        NONE = "none", "No AI"
        ASSISTED = "assisted", "Written with AI assistance"
        GENERATED = "generated", "Generated with AI"

    parent_page_types = ["articles.ArticleIndexPage"]  # noqa: RUF012
    is_creatable = True

    summary = StreamField(SUMMARY_BLOCKS, blank=True, use_json_field=True, max_num=1)

    related_datasets = ParentalManyToManyField(
        "datasets.Dataset",
        blank=True,
        related_name="related_articles",
    )

    published_date = models.DateField(
        null=True,
        blank=True,
        help_text="Leave blank to use the date it was first published.",
    )
    updated_date = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "Optional. Set this when you make a change readers should know "
            "about. Shown as 'Updated <date>'; leave blank to show nothing."
        ),
    )

    ai_involvement = models.CharField(
        max_length=20,
        choices=AIInvolvement.choices,
        default=AIInvolvement.NONE,
        help_text="How much AI was used to write this article. Be honest: readers see this.",
    )
    ai_tool = models.CharField(
        max_length=100,
        blank=True,
        help_text="The AI tool's name, as shown to readers",
    )
    ai_note = models.TextField(
        max_length=500,
        blank=True,
        help_text=(
            "Optional. Anything more specific, such as which parts and how "
            "they were checked. Plain text, up to 500 characters."
        ),
    )

    content_panels = BasePage.content_panels + [
        FieldPanel("summary"),
        FieldPanel("related_datasets"),
        InlinePanel(
            "credits",
            heading="People",
            label="Person",
            help_text=(
                "Who wrote, edited or reviewed this article. They are shown "
                "in this order."
            ),
        ),
        MultiFieldPanel(
            [
                FieldPanel("published_date"),
                FieldPanel("updated_date"),
            ],
            heading="Dates",
        ),
        MultiFieldPanel(
            [
                # Headings spelled out: Django's labels from the field names
                # would read "Ai tool".
                FieldPanel(
                    "ai_involvement", widget=RadioSelect, heading="AI involvement"
                ),
                FieldPanel("ai_tool", heading="AI tool"),
                FieldPanel("ai_note", heading="AI note"),
            ],
            heading="AI involvement",
        ),
    ]

    search_fields = BasePage.search_fields + [
        index.SearchField("summary"),
    ]

    @property
    def display_published_date(self) -> date | None:
        """The date shown as "Published": the editor's own date, else the
        day it was first published, else nothing (a never-published draft)."""
        if self.published_date:
            return self.published_date
        if self.first_published_at:
            return timezone.localdate(self.first_published_at)
        return None

    def credit_lines(self) -> list[tuple[str, list[Person]]]:
        """Credited people as (label, people) pairs, in the order By,
        Edited by, Reviewed by. Within a line, people keep the order the
        editor gave them. Roles with nobody are left out."""
        credits = sorted(self.credits.all(), key=lambda credit: credit.sort_order or 0)
        lines = []
        for role, label in (
            (ArticleCredit.Role.AUTHOR, "By"),
            (ArticleCredit.Role.EDITOR, "Edited by"),
            (ArticleCredit.Role.REVIEWER, "Reviewed by"),
        ):
            people = [credit.person for credit in credits if credit.role == role]
            if people:
                lines.append((label, people))
        return lines

    @property
    def has_reviewer(self) -> bool:
        return any(
            credit.role == ArticleCredit.Role.REVIEWER for credit in self.credits.all()
        )

    @property
    def error_report_mailto(self) -> str:
        subject = quote(f"Article: {self.title}", safe="")
        return f"mailto:{CONTACT_EMAIL}?subject={subject}"


class ArticleCredit(Orderable):
    """One person's role on one article. The order in the admin is the
    order shown to readers."""

    class Role(models.TextChoices):
        AUTHOR = "author", "Author"
        EDITOR = "editor", "Editor"
        REVIEWER = "reviewer", "Reviewer"

    page = ParentalKey(
        "articles.ArticlePage",
        on_delete=models.CASCADE,
        related_name="credits",
    )
    # PROTECT: deleting a person who is credited anywhere must fail, not
    # silently remove the credit. No reverse name is needed for that.
    person = models.ForeignKey(
        Person,
        on_delete=models.PROTECT,
        related_name="+",
    )
    role = models.CharField(max_length=20, choices=Role.choices)

    panels = [  # noqa: RUF012
        FieldPanel("person"),
        FieldPanel("role"),
    ]

    def __str__(self) -> str:
        return f"{self.person} ({self.get_role_display()})"
