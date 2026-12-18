"""iCalendar (RFC 5545) for the schedule: the whole programme, or one person's picks.

Hand-written rather than a dependency: the format needs only escaping, line
folding and CRLFs, and the site has kept its requirements to four packages.
"""

import datetime as dt
from collections.abc import Iterable

from djangocon.site.utils.event import get_event
from djangocon.site.utils.schedule import Extra
from djangocon.site.utils.schedule import Session

LINE_LIMIT = 75


def escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Split a content line into 75-octet pieces, never inside a UTF-8 character."""
    out, current = [], ""
    for char in line:
        limit = LINE_LIMIT if not out else LINE_LIMIT - 1
        if len((current + char).encode()) > limit:
            out.append(current)
            current = char
        else:
            current += char
    out.append(current)
    return "\r\n ".join(out)


def _utc(value: dt.datetime) -> str:
    return value.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def calendar(sessions: Iterable[Session], name: str, stamp: dt.datetime, extras: Iterable[Extra] = ()) -> str:
    """The sessions, then the extras (registration, lightning talks, the sprints), as one calendar."""
    event = get_event()
    venue = event.venue.address

    def vevent(row: Session | Extra, uid: str, description: str, location: str, url: str) -> list[str]:
        return [
            "BEGIN:VEVENT",
            f"UID:{uid}@{event.domain}",
            f"DTSTAMP:{_utc(stamp)}",
            f"DTSTART:{_utc(row.start)}",
            f"DTEND:{_utc(row.end)}",
            f"SUMMARY:{escape(row.title)}",
            *([f"DESCRIPTION:{escape(description)}"] if description else []),
            f"LOCATION:{escape(location)}",
            *([f"URL:{url}"] if url else []),
            "END:VEVENT",
        ]

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//DjangoCon Europe//{event.year} schedule//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(name)}",
        "X-WR-TIMEZONE:Europe/Vienna",
        "REFRESH-INTERVAL;VALUE=DURATION:PT2H",
        "X-PUBLISHED-TTL:PT2H",
    ]
    for session in sessions:
        if not session.is_scheduled:
            continue
        url = f"{event.site}/talks/{session.code}/"
        lines += vevent(
            session,
            uid=session.code,
            description="\n\n".join(part for part in (session.speaker_names, session.abstract, url) if part),
            location=f"{session.room.title()}, {venue}" if session.room else venue,
            url=url,
        )
    for extra in extras:
        url = f"{event.site}{extra.url}" if extra.url.startswith("/") else extra.url
        lines += vevent(extra, uid=extra.uid, description=url, location=extra.where or venue, url=url)
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)
