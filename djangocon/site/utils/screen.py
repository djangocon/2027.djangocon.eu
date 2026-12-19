"""What the signage screen at the venue shows (``/screen/``, templates/pages/screen.html).

The page is left open on a TV for the whole day, so the server sends it
everything once and screen.js works out what is on from the clock: the timed
sessions and extras as data, and the slides that rotate beside them as markup.
"""

import datetime as dt
import re

from django.http import QueryDict
from django.utils.text import slugify

from djangocon.site.utils.event import get_event
from djangocon.site.utils.schedule import Schedule

THEMES = ("dark", "light")

_LIGHTNING = re.compile(r"\blightning\b", re.IGNORECASE)


def rows(schedule: Schedule, rooms: tuple[str, ...]) -> list[dict]:
    """The sessions in ``rooms`` and every extra, in running order.

    Extras carry ``lightning`` when they are a lightning talk slot: the sign-up
    slide is only worth showing while one is still to come.
    """
    sessions = [
        {
            "kind": "session",
            "title": session.title,
            "type": session.type,
            "room": session.room,
            "speakers": session.speaker_names,
            "start": session.start.isoformat(),
            "end": session.end.isoformat(),
        }
        for session in schedule.scheduled
        if session.room in rooms
    ]
    extras = [
        {
            "kind": extra.kind,
            "title": extra.title,
            "where": extra.where,
            "lightning": bool(_LIGHTNING.search(extra.title)),
            "start": extra.start.isoformat(),
            "end": extra.end.isoformat(),
        }
        for extra in schedule.extras
    ]
    return sorted([*sessions, *extras], key=lambda row: row["start"])


def theme(query: QueryDict) -> str:
    """``?theme=light`` for a bright room; anything else is the dark screen."""
    wanted = query.get("theme", "")
    return wanted if wanted in THEMES else THEMES[0]


PREVIEW_TIMES = ((1, "08:00"), (1, "14:50"), (2, "11:10"), (3, "17:00"))


def preview_moments() -> list[tuple[str, str]]:
    """A few moments of the conference to look at the screen at, as (label, ``?now=`` value)."""
    event = get_event()
    days = [
        (f"Day {day} · {time}", f"{event.start + dt.timedelta(days=day - 1)}T{time}") for day, time in PREVIEW_TIMES
    ]
    return [("Real time", ""), *days, ("Sprints", f"{event.sprints_start}T10:00")]


def options(path: str, query: QueryDict, rooms: tuple[str, ...], *, preview: bool = False) -> list[dict]:
    """The flags the screen takes in its address, for the menu behind the icon in its corner.

    Every choice is a link to the same screen with that one flag changed and
    the others kept, so whoever sets up a display can click their way to the
    address to bookmark. The default of each flag is the address without it.
    With ``preview`` (DEBUG) the menu also offers ``?now=``, the moment to
    show the screen at.
    """

    def choice(label: str, flag: str, value: str, current: str) -> dict:
        changed = query.copy()
        changed.pop(flag, None)
        if value:
            changed[flag] = value
        url = f"{path}?{changed.urlencode()}" if changed else path
        return {"label": label, "url": url, "current": value == current}

    shown = theme(query)
    shown = "" if shown == THEMES[0] else shown
    room = slugify(query.get("room", ""))
    moment = query.get("now", "")
    moments = {
        "label": "Preview",
        "flag": "now",
        "choices": [choice(label, "now", value, moment) for label, value in preview_moments()],
    }
    return [
        {
            "label": "Theme",
            "flag": "theme",
            "choices": [
                choice("Dark", "theme", "", shown),
                choice("Light", "theme", "light", shown),
            ],
        },
        {
            "label": "Rooms",
            "flag": "room",
            "choices": [
                choice("All rooms", "room", "", room),
                *(choice(name, "room", slugify(name), room) for name in rooms),
            ],
        },
        *([moments] if preview else []),
    ]


def sponsor_slides(sponsors: dict[str, list[dict]]) -> list[dict]:
    """One slide per sponsor, tiers in order, each logo shown large on its own.

    Every slide carries its tier and the sponsor's address without the scheme,
    short enough to read from across the room.
    """
    return [
        {**sponsor, "tier": tier, "domain": _domain(sponsor.get("url", ""))}
        for tier, entries in sponsors.items()
        for sponsor in entries
    ]


def _domain(url: str) -> str:
    """``https://www.example.com/cloud/`` -> ``example.com/cloud``."""
    return re.sub(r"^(?:https?://)?(?:www\.)?", "", url).rstrip("/")
