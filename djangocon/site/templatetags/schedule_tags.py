"""Template helpers for the programme (see utils/schedule.py)."""

from django import template
from django.urls import reverse

from djangocon.site.utils import schedule as schedule_module

register = template.Library()


@register.simple_tag
def get_schedule():
    """``{% get_schedule as schedule %}``, for content layouts that the page view does not feed."""
    return schedule_module.get_schedule()


@register.filter
def initials(name: str) -> str:
    """ "Ada Lovelace" -> "AL": the stand-in for a speaker without a photo."""
    parts = [part for part in name.replace("-", " ").split() if part[:1].isalpha()]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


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
