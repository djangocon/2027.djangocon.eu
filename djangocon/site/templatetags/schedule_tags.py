"""Template helpers for the programme (see utils/schedule.py)."""

from functools import lru_cache

import markdown as md
from django import template
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import SafeString
from django.utils.safestring import mark_safe
from markdown.treeprocessors import Treeprocessor

from djangocon.site.utils import schedule as schedule_module

register = template.Library()

_SAFE_SCHEMES = ("https://", "http://", "mailto:")


class _SpeakerText(Treeprocessor):
    """Keeps what speakers write from reaching past their own paragraphs.

    Links go only to the web or to an email address, and headings start at
    <h3>, below the page's own <h1> and <h2>.
    """

    def run(self, root):
        for element in root.iter():
            if element.tag == "a":
                if element.get("href", "").strip().lower().startswith(_SAFE_SCHEMES):
                    element.set("rel", "nofollow noopener")
                else:
                    element.attrib.pop("href", None)
            elif element.tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                element.tag = f"h{min(int(element.tag[1]) + 2, 6)}"


@lru_cache(maxsize=512)
def _render_pretalx(text: str) -> str:
    parser = md.Markdown(extensions=["fenced_code", "nl2br", "sane_lists"])
    # Raw HTML comes out as text, and no images: they would load from wherever
    # the speaker pointed, which the site keeps visitors' browsers away from.
    parser.preprocessors.deregister("html_block")
    for pattern in ("html", "image_link", "image_reference", "short_image_ref"):
        parser.inlinePatterns.deregister(pattern)
    parser.treeprocessors.register(_SpeakerText(parser), "speaker_text", 0)
    return parser.convert(text)


@register.filter
def pretalx_markdown(text: str) -> SafeString:
    """A session's abstract or description, written in pretalx's Markdown, as HTML."""
    return mark_safe(_render_pretalx(text or ""))  # noqa: S308 - raw HTML is switched off above


@register.simple_tag
def get_schedule():
    """``{% get_schedule as schedule %}``, for content layouts that the page view does not feed."""
    return schedule_module.get_schedule()


@register.simple_tag
def speaker_url(speaker) -> str:
    """The address of a speaker's own page; the list of speakers for someone without one."""
    slug = schedule_module.get_schedule().slug_of(speaker)
    if not slug:
        return reverse("subpage", args=["talks", "speakers"])
    return reverse("speaker", args=[slug])


@register.filter
def initials(name: str) -> str:
    """ "Ada Lovelace" -> "AL": the stand-in for a speaker without a photo."""
    parts = [part for part in name.replace("-", " ").split() if part[:1].isalpha()]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


@register.simple_tag
def live_sessions(schedule, now, limit: int = 0) -> list[dict]:
    """What is on at ``now`` and what comes next, as project.js picks it once it runs.

    With a ``limit``, the sessions on now and then the next to start, up to
    that many. Without one, what is on and what is next in each room.
    """
    live = [session for session in schedule.scheduled if session.start <= now < session.end]
    coming = [session for session in schedule.scheduled if session.start > now]
    if limit:
        picked = [*live, *coming][:limit]
    else:
        picked = []
        for room in dict.fromkeys(session.room for session in schedule.scheduled):
            for pool in (live, coming):
                picked += [session for session in pool if session.room == room][:1]
    today = timezone.localdate(now)
    return [
        {
            "session": session,
            "is_live": session.start <= now,
            "is_today": timezone.localdate(session.start) == today,
        }
        for session in picked
    ]


@register.filter
def live_data(schedule) -> list[dict]:
    """The timed sessions in the shape project.js needs for "on now" and "up next".

    Rendered through ``json_script``, which escapes it for a <script> tag.
    """
    return [
        {
            "code": session.code,
            "title": session.title,
            "room": session.room.title(),
            "speakers": session.speaker_names,
            "start": session.start.isoformat(),
            "end": session.end.isoformat(),
            "url": reverse("talk", args=[session.code]),
        }
        for session in schedule.scheduled
    ]
