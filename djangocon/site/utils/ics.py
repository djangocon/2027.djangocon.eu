"""iCalendar (RFC 5545) for the schedule: the whole programme, or one person's picks.

Hand-written rather than a dependency: the format needs only escaping, line
folding and CRLFs, and the site has kept its requirements to four packages.
"""

import datetime as dt
from collections.abc import Iterable

from djangocon.site.utils.schedule import Session

VENUE = "SoWi University Innsbruck, Universitätsstrasse 15, 6020 Innsbruck, Austria"
SITE = "https://2027.djangocon.eu"
# How long a line may be before it must be folded, in octets (RFC 5545 3.1).
LINE_LIMIT = 75


def escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Split a content line into 75-octet pieces, never inside a UTF-8 character."""
    out, current = [], ""
    for char in line:
        limit = LINE_LIMIT if not out else LINE_LIMIT - 1  # continuation lines start with a space
        if len((current + char).encode()) > limit:
            out.append(current)
            current = char
        else:
            current += char
    out.append(current)
    return "\r\n ".join(out)


def _utc(value: dt.datetime) -> str:
    return value.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def calendar(sessions: Iterable[Session], name: str, stamp: dt.datetime) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DjangoCon Europe//2027 schedule//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(name)}",
        "X-WR-TIMEZONE:Europe/Vienna",
        # Subscribed calendars re-fetch on this interval, so a room change in
        # pretalx reaches people's phones without them doing anything.
        "REFRESH-INTERVAL;VALUE=DURATION:PT2H",
        "X-PUBLISHED-TTL:PT2H",
    ]
    for session in sessions:
        if not session.is_scheduled:
            continue
        url = f"{SITE}/talks/{session.code}/"
        description = "\n\n".join(part for part in (session.speaker_names, session.abstract, url) if part)
        location = f"{session.room.title()}, {VENUE}" if session.room else VENUE
        lines += [
            "BEGIN:VEVENT",
            f"UID:{session.code}@2027.djangocon.eu",
            f"DTSTAMP:{_utc(stamp)}",
            f"DTSTART:{_utc(session.start)}",
            f"DTEND:{_utc(session.end)}",
            f"SUMMARY:{escape(session.title)}",
            f"DESCRIPTION:{escape(description)}",
            f"LOCATION:{escape(location)}",
            f"URL:{url}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)
