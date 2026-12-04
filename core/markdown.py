import re

import markdown as md
import nh3
from django.utils.safestring import mark_safe
from markdown.extensions.tables import TableExtension

# What python-markdown's "extra" extension can produce: headings, paragraphs,
# lists, tables, code, footnotes, abbreviations, definition lists, links and
# images. Anything else typed into a Markdown block as raw HTML is dropped.
ALLOWED_TAGS = {
    "a",
    "abbr",
    "b",
    "blockquote",
    "br",
    "code",
    "dd",
    "del",
    "div",
    "dl",
    "dt",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "img",
    "li",
    "ol",
    "p",
    "pre",
    "span",
    "strong",
    "sub",
    "sup",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "ul",
}

ALLOWED_ATTRIBUTES = {
    "*": {"class", "title"},
    "a": {"href"},
    "img": {"src", "alt"},
    # Footnote references and notes link to each other by id.
    "sup": {"id"},
    "li": {"id"},
    # Column alignment in tables, e.g. align="left". The page's Content
    # Security Policy forbids style attributes, so the stylesheet turns these
    # into text-align rules.
    "th": {"align"},
    "td": {"align"},
}

# Links and images may only point to the web or an email address (relative and
# #fragment links are still allowed). This drops javascript: and data: URLs.
ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}


def render_markdown(value):
    if not value:
        return ""
    html = md.markdown(
        value,
        # Registered after "extra" so it replaces extra's own tables extension.
        extensions=["extra", TableExtension(use_align_attribute=True)],
    )
    html = nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        # nh3 would add rel="noopener noreferrer" to every link, including
        # internal ones; the external links get it (with target) just below.
        link_rel=None,
    )
    html = re.sub(
        r'<a href="(https?://[^"]+)"',
        r'<a href="\1" target="_blank" rel="noopener noreferrer"',
        html,
    )
    return mark_safe(html)
