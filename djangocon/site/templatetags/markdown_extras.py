import datetime as dt
import re

from django import template
from django.template.loader import select_template
from django.utils import timezone

from djangocon.site.utils.content import render_markdown_file

register = template.Library()

# Content files that name a layout with no matching template fall back to this,
# so a typo in a .md file degrades to a plain page instead of a 500.
FALLBACK_LAYOUT = "simple"


@register.filter
def markdown(path):
    """Render a content file path to ``{"html", "meta"}``."""
    return render_markdown_file(path)


@register.filter
def layout_template(content):
    """Template path for a parsed file's ``layout:``, falling back when it's missing."""
    layout = content["meta"].get("layout", [None])[0]
    candidates = [f"modules/{layout}.html"] if layout else []
    candidates.append(f"modules/{FALLBACK_LAYOUT}.html")
    return select_template(candidates).template.name


@register.filter
def meta(content, key):
    """First value of a metadata key, or an empty string (``content|meta:"title"``)."""
    return content["meta"].get(key, [""])[0]


# One milestone in content/home/dates.md: <div class="date-item" data-date="2026-11-15">...</div>
DATE_ITEM = re.compile(
    r'<div class="date-item(?P<classes>[^"]*)" data-date="(?P<date>\d{4}-\d{2}-\d{2})">(?P<body>.*?)</div>',
    re.DOTALL,
)
DATE_CHECK = (
    '<span class="date-check" title="Done">'
    '<span aria-hidden="true">✓</span><span class="visually-hidden">(done)</span></span>'
)


@register.filter
def mark_past_dates(html, today=None):
    """Tick the important dates that have come, so nobody has to edit them by hand.

    A milestone gets the check mark and the muted ``is-past`` style from its
    ``data-date`` day on (Europe/Vienna, the site's TIME_ZONE). For a range such
    as the main conference, ``data-date`` is the first day.
    """
    today = today or timezone.localdate()

    def tick(match):
        if dt.date.fromisoformat(match["date"]) > today:
            return match[0]
        classes = match["classes"] if "is-past" in match["classes"] else match["classes"] + " is-past"
        return (
            f'<div class="date-item{classes}" data-date="{match["date"]}">{match["body"].rstrip()} {DATE_CHECK}</div>'
        )

    return DATE_ITEM.sub(tick, html)
