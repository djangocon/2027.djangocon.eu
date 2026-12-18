"""The talks, read from ``content/schedule.json``.

That file is written by ``manage.py fetch_schedule`` from pretalx, where the
programme is actually managed, and committed like every other content file.
Serving it from the repository rather than calling pretalx per request keeps
the site free of a runtime dependency (a pretalx outage cannot take the
schedule page down) and lets the review of a schedule change happen in a PR.

Before the schedule is released, pretalx only publishes the featured sessions,
so the file then holds sessions with no ``start``, ``end`` or ``room``. Every
helper here copes with that: the schedule page shows them as a list of
featured sessions, the calendar feed just leaves them out, and the homepage
shows a few of them.

What is on the timetable without being a session is an ``Extra``. The breaks,
registration and lightning talks come from pretalx too and sit in the same
file; the sprints and the party are not in pretalx and are written by hand in
``content/schedule_extras.json``.
"""

import datetime as dt
import re
from dataclasses import dataclass
from dataclasses import field
from functools import cached_property
from itertools import groupby

from django.utils import timezone
from django.utils.text import slugify

from djangocon.site.utils.content import content_dir
from djangocon.site.utils.content import load_json
from djangocon.site.utils.event import get_event

SCHEDULE_FILE = "schedule.json"
RECORDINGS_FILE = "recordings.json"
EXTRAS_FILE = "schedule_extras.json"


@dataclass(frozen=True)
class Speaker:
    name: str
    code: str = ""
    avatar: str = ""
    avatar_thumb: str = ""
    biography: str = ""


@dataclass(frozen=True)
class Session:
    code: str
    title: str
    type: str = ""
    track: str = ""
    abstract: str = ""
    description: str = ""
    room: str = ""
    url: str = ""
    start: dt.datetime | None = None
    end: dt.datetime | None = None
    do_not_record: bool = False
    speakers: tuple[Speaker, ...] = field(default_factory=tuple)
    video: str = ""

    @property
    def is_scheduled(self) -> bool:
        return self.start is not None and self.end is not None

    @property
    def speaker_names(self) -> str:
        names = [speaker.name for speaker in self.speakers]
        if len(names) <= 1:
            return "".join(names)
        return ", ".join(names[:-1]) + " & " + names[-1]

    @property
    def duration_minutes(self) -> int | None:
        if not self.is_scheduled:
            return None
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def card(self) -> str:
        """Static path of the share card ``fetch_schedule`` draws for this session."""
        return f"images/og/talks/{self.code}.png"


def _parse_datetime(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    parsed = dt.datetime.fromisoformat(value)
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


_YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_YOUTUBE_URL = re.compile(
    r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|live/|embed/|shorts/)|youtu\.be/)"
    r"([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])"
)


def youtube_id(value: str) -> str:
    """The video id in a YouTube link (watch, youtu.be, live, embed, shorts) or a bare id; "" if it is neither."""
    value = value.strip()
    if _YOUTUBE_ID.fullmatch(value):
        return value
    match = _YOUTUBE_URL.match(value)
    return match.group(1) if match else ""


def recordings() -> dict[str, str]:
    """Talk code -> YouTube video id, from ``content/recordings.json``.

    pretalx knows nothing of the videos, and schedule.json is rewritten by
    every fetch, so the links live in a file of their own that editors fill in
    as the recordings go up. A link that is not a YouTube video is left out
    here; tests/test_recordings.py fails the build on one, and on a code that
    is not in the schedule, so a typo cannot reach the site unnoticed.
    """
    if not (content_dir() / RECORDINGS_FILE).exists():
        return {}
    videos = load_json(RECORDINGS_FILE).get("videos", {})
    return {code: video for code, url in videos.items() if (video := youtube_id(url))}


def _session(data: dict, video: str = "") -> Session:
    return Session(
        video=video,
        code=data["code"],
        title=data["title"],
        type=data.get("type", ""),
        track=data.get("track", ""),
        abstract=data.get("abstract", ""),
        description=data.get("description", ""),
        room=data.get("room", ""),
        url=data.get("url", ""),
        start=_parse_datetime(data.get("start")),
        end=_parse_datetime(data.get("end")),
        do_not_record=bool(data.get("do_not_record")),
        speakers=tuple(
            Speaker(
                name=speaker["name"],
                code=speaker.get("code", ""),
                avatar=speaker.get("avatar", ""),
                avatar_thumb=speaker.get("avatar_thumb", ""),
                biography=speaker.get("biography", ""),
            )
            for speaker in data.get("speakers", [])
        ),
    )


@dataclass(frozen=True)
class Extra:
    """Something on the timetable that is not a session: lunch, registration, the sprints.

    ``kind`` is "break" for a pause (coffee, lunch) and "event" for something
    to turn up to (registration, lightning talks, the party). Breaks are drawn
    quieter and left out of the calendar feed. ``where`` is free text, for the
    ones that are not at the venue; ``url`` links the title to a page.
    """

    title: str
    start: dt.datetime
    end: dt.datetime
    kind: str = "event"
    where: str = ""
    url: str = ""

    @property
    def is_break(self) -> bool:
        return self.kind == "break"

    @property
    def uid(self) -> str:
        """Stable across fetches as long as the title and start are: the calendar feed's UID."""
        return f"{slugify(self.title)}-{self.start.astimezone(dt.UTC):%Y%m%dT%H%M}"


def _extra(data: dict) -> Extra:
    return Extra(
        title=data["title"],
        start=_parse_datetime(data["start"]),
        end=_parse_datetime(data["end"]),
        kind=data.get("kind") or "event",
        where=data.get("where", ""),
        url=data.get("url", ""),
    )


def hand_written_extras() -> list[dict]:
    """What pretalx does not hold (the sprints, the party), from ``content/schedule_extras.json``.

    schedule.json is rewritten by every fetch, so these live in a file of
    their own, like the recordings.
    """
    if not (content_dir() / EXTRAS_FILE).exists():
        return []
    return load_json(EXTRAS_FILE).get("extras", [])


@dataclass(frozen=True)
class Cell:
    column: int
    session: Session


@dataclass(frozen=True)
class Slot:
    """What starts at the same time: sessions, one per room in room order, and extras, which span the rooms."""

    start: dt.datetime
    cells: tuple[Cell, ...]
    extras: tuple[Extra, ...] = ()


@dataclass(frozen=True)
class Day:
    date: dt.date
    slots: tuple[Slot, ...]

    @property
    def anchor(self) -> str:
        return f"day-{self.date:%a}".lower()

    @property
    def has_sessions(self) -> bool:
        """False for a day of extras only (the sprints): it is on the page, but gets no chip in the day menu."""
        return any(slot.cells for slot in self.slots)


@dataclass(frozen=True)
class Profile:
    """A speaker, the sessions they give and the slug of the page that says so."""

    slug: str
    speaker: Speaker
    sessions: tuple[Session, ...]


@dataclass(frozen=True)
class Schedule:
    sessions: tuple[Session, ...]
    rooms: tuple[str, ...]
    source: str
    extras: tuple[Extra, ...] = ()

    @property
    def is_released(self) -> bool:
        return self.source == "schedule" and any(session.is_scheduled for session in self.sessions)

    @cached_property
    def _by_code(self) -> dict[str, Session]:
        return {session.code: session for session in self.sessions}

    def get(self, code: str) -> Session | None:
        return self._by_code.get(code)

    @cached_property
    def _room_order(self) -> dict[str, int]:
        return {room: index for index, room in enumerate(self.rooms)}

    @cached_property
    def scheduled(self) -> tuple[Session, ...]:
        """Sessions with a time and a room, in running order."""
        last = len(self._room_order)
        timed = (session for session in self.sessions if session.is_scheduled)
        return tuple(sorted(timed, key=lambda s: (s.start, self._room_order.get(s.room, last), s.title)))

    @cached_property
    def calendar_extras(self) -> tuple[Extra, ...]:
        """The extras worth a calendar entry: everything but the breaks."""
        return tuple(extra for extra in self.extras if not extra.is_break)

    @cached_property
    def days(self) -> tuple[Day, ...]:
        """The timetable: each day's sessions and extras, grouped by the time they start."""
        rows = sorted([*self.scheduled, *self.extras], key=lambda row: row.start)
        days = []
        for date, day_rows in groupby(rows, key=lambda row: timezone.localtime(row.start).date()):
            slots = []
            for start, group in groupby(day_rows, key=lambda row: row.start):
                starting = tuple(group)
                slots.append(
                    Slot(
                        start=start,
                        cells=tuple(
                            Cell(column=self._room_order.get(row.room, 0) + 1, session=row)
                            for row in starting
                            if isinstance(row, Session)
                        ),
                        extras=tuple(row for row in starting if isinstance(row, Extra)),
                    )
                )
            days.append(Day(date=date, slots=tuple(slots)))
        return tuple(days)

    @cached_property
    def types(self) -> tuple[str, ...]:
        """The session types (Talk, Workshop, ...), for the schedule's filter."""
        return tuple(sorted({session.type for session in self.sessions if session.type}))

    @cached_property
    def speakers(self) -> tuple[Speaker, ...]:
        """Every speaker once, those with a photo first, then by name."""
        seen: dict[str, Speaker] = {}
        for session in self.sessions:
            for speaker in session.speakers:
                seen.setdefault(speaker.code or speaker.name, speaker)
        return tuple(sorted(seen.values(), key=lambda s: (not s.avatar, s.name.casefold())))

    @cached_property
    def profiles(self) -> tuple[Profile, ...]:
        """Every speaker once, by name, with their sessions and the slug of their page.

        The slug is the name (/talks/speakers/ada-lovelace/). A name that
        leaves nothing in a slug falls back on the pretalx code, and a second
        speaker with a name already taken gets their code after it, so two
        people never share a page.
        """
        sessions: dict[str, list[Session]] = {}
        people: dict[str, Speaker] = {}
        for session in self.sessions:
            for speaker in session.speakers:
                key = speaker.code or speaker.name
                people.setdefault(key, speaker)
                sessions.setdefault(key, []).append(session)
        taken: set[str] = set()
        profiles = []
        for key in sorted(people, key=lambda key: (people[key].name.casefold(), key)):
            speaker = people[key]
            code = slugify(speaker.code)
            slug = slugify(speaker.name) or code or "speaker"
            if slug in taken:
                slug = f"{slug}-{code or len(taken)}"
            taken.add(slug)
            running = sorted(sessions[key], key=lambda s: s.start.timestamp() if s.start else float("inf"))
            profiles.append(Profile(slug=slug, speaker=speaker, sessions=tuple(running)))
        return tuple(profiles)

    @cached_property
    def _profile_by_slug(self) -> dict[str, Profile]:
        return {profile.slug: profile for profile in self.profiles}

    @cached_property
    def _slug_by_speaker(self) -> dict[str, str]:
        return {profile.speaker.code or profile.speaker.name: profile.slug for profile in self.profiles}

    def profile(self, slug: str) -> Profile | None:
        return self._profile_by_slug.get(slug)

    def slug_of(self, speaker: Speaker) -> str:
        """The slug of a speaker's page, or "" for someone who is not in the programme."""
        return self._slug_by_speaker.get(speaker.code or speaker.name, "")

    @cached_property
    def lineup(self) -> tuple[tuple[Speaker, tuple[Session, ...]], ...]:
        """Every speaker with their sessions, by name."""
        return tuple((profile.speaker, profile.sessions) for profile in self.profiles)


EMPTY = Schedule(sessions=(), rooms=(), source="featured")


_built: tuple[tuple, Schedule] | None = None


def _mtime(path) -> float | None:
    return path.stat().st_mtime if path.exists() else None


def get_schedule() -> Schedule:
    """The schedule in ``content/schedule.json``, or an empty one if it has not been fetched yet."""
    global _built  # noqa: PLW0603
    path = content_dir() / SCHEDULE_FILE
    if not path.exists():
        return EMPTY
    key = (path, _mtime(path), _mtime(content_dir() / RECORDINGS_FILE), _mtime(content_dir() / EXTRAS_FILE))
    if _built is not None and _built[0] == key:
        return _built[1]
    data = load_json(SCHEDULE_FILE)
    videos = recordings()
    extras = [_extra(item) for item in [*data.get("extras", []), *hand_written_extras()]]
    schedule = Schedule(
        sessions=tuple(_session(item, videos.get(item["code"], "")) for item in data.get("sessions", [])),
        rooms=tuple(data.get("rooms", [])),
        source=data.get("source", "featured"),
        extras=tuple(sorted(extras, key=lambda extra: (extra.start, extra.title))),
    )
    _built = (key, schedule)
    return schedule


def event_phase(now: dt.datetime | None = None) -> str:
    """ "before", "during" or "after" the conference, in Innsbruck's time."""
    today = timezone.localdate(now or timezone.now())
    event = get_event()
    if today < event.start:
        return "before"
    if today <= event.end:
        return "during"
    return "after"


def event_day(now: dt.datetime | None = None) -> dict | None:
    """Which day of the conference it is in Innsbruck, for the companion's header; None outside it.

    {"number": 2, "of": 5, "date": date(2027, 2, 18), "kind": "Conference"}
    """
    today = timezone.localdate(now or timezone.now())
    event = get_event()
    if not event.start <= today <= event.end:
        return None
    return {
        "number": (today - event.start).days + 1,
        "of": (event.end - event.start).days + 1,
        "date": today,
        "kind": "Sprints" if today >= event.sprints_start else "Conference",
    }


def doors_open() -> dt.datetime:
    return get_event().doors_open_at
