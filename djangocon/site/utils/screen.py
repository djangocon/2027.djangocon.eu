"""What the signage screen at the venue shows (``/screen/``, templates/pages/screen.html).

The page is left open on a TV for the whole day, so the server sends it
everything once and screen.js works out what is on from the clock: the timed
sessions and extras as data, and the slides that rotate beside them as markup.
"""

import re

from djangocon.site.utils.schedule import Schedule

SPONSORS_PER_SLIDE = 4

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


def sponsor_slides(sponsors: dict[str, list[dict]]) -> list[list[tuple[str, list[dict]]]]:
    """The sponsor tiers, in order, cut into slides of a few logos each.

    A tier is never split: one with more logos than fit gets a slide to itself.
    """
    slides: list[list[tuple[str, list[dict]]]] = []
    count = 0
    for tier, entries in sponsors.items():
        if not slides or count + len(entries) > SPONSORS_PER_SLIDE:
            slides.append([])
            count = 0
        slides[-1].append((tier, entries))
        count += len(entries)
    return slides
