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
"""

import datetime as dt
import re
from dataclasses import dataclass
from dataclasses import field
from functools import cached_property
from itertools import groupby

from django.utils import timezone

from djangocon.site.utils.content import content_dir
from djangocon.site.utils.content import load_json

SCHEDULE_FILE = "schedule.json"
RECORDINGS_FILE = "recordings.json"

# The site's event timeline. The schedule only knows about talks; these are
# the days the conference as a whole runs, and drive the home page phase.
EVENT_START = dt.date(2027, 2, 17)
EVENT_END = dt.date(2027, 2, 21)
# When the countdown hits zero: registration on the first morning.
DOORS_OPEN = dt.time(8, 30)


@dataclass(frozen=True)
class Speaker:
    name: str
    code: str = ""
    avatar: str = ""  # a static path, e.g. "images/speakers/ABC123.webp" (320px)
    avatar_thumb: str = ""  # its 64px copy, for the 32px avatars on session cards
    biography: str = ""


@dataclass(frozen=True)
class Session:
    code: str
    title: str
    type: str = ""
    track: str = ""
    abstract: str = ""
    room: str = ""
    url: str = ""
    start: dt.datetime | None = None
    end: dt.datetime | None = None
    do_not_record: bool = False
    speakers: tuple[Speaker, ...] = field(default_factory=tuple)
    video: str = ""  # the YouTube video id of the recording, from content/recordings.json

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
class Cell:
    column: int  # 1-based room column, for the grid
    session: Session


@dataclass(frozen=True)
class Slot:
    """Sessions that start at the same time, one per room, in room order."""

    start: dt.datetime
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Day:
    date: dt.date
    slots: tuple[Slot, ...]

    @property
    def anchor(self) -> str:
        return f"day-{self.date:%a}".lower()


@dataclass(frozen=True)
class Schedule:
    sessions: tuple[Session, ...]
    rooms: tuple[str, ...]
    source: str  # "schedule" once pretalx has released it, "featured" before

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
    def days(self) -> tuple[Day, ...]:
        days = []
        for date, day_sessions in groupby(self.scheduled, key=lambda s: timezone.localtime(s.start).date()):
            slots = tuple(
                Slot(
                    start=start,
                    cells=tuple(Cell(column=self._room_order.get(s.room, 0) + 1, session=s) for s in sessions),
                )
                for start, sessions in groupby(day_sessions, key=lambda s: s.start)
            )
            days.append(Day(date=date, slots=slots))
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
    def lineup(self) -> tuple[tuple[Speaker, tuple[Session, ...]], ...]:
        """Every speaker with their sessions, by name, for the speakers page."""
        sessions: dict[str, list[Session]] = {}
        people: dict[str, Speaker] = {}
        for session in self.sessions:
            for speaker in session.speakers:
                key = speaker.code or speaker.name
                people.setdefault(key, speaker)
                sessions.setdefault(key, []).append(session)
        order = sorted(people, key=lambda key: people[key].name.casefold())
        return tuple((people[key], tuple(sessions[key])) for key in order)


EMPTY = Schedule(sessions=(), rooms=(), source="featured")


# ((path, mtimes), schedule): parsing ~100 sessions on every request is wasted
# work, and like the other content files an edit to either file must show up
# without a restart.
_built: tuple[tuple, Schedule] | None = None


def _mtime(path) -> float | None:
    return path.stat().st_mtime if path.exists() else None


def get_schedule() -> Schedule:
    """The schedule in ``content/schedule.json``, or an empty one if it has not been fetched yet."""
    global _built  # noqa: PLW0603 -- a one-slot cache, like the ones in utils/content.py
    path = content_dir() / SCHEDULE_FILE
    if not path.exists():
        return EMPTY
    key = (path, _mtime(path), _mtime(content_dir() / RECORDINGS_FILE))
    if _built is not None and _built[0] == key:
        return _built[1]
    data = load_json(SCHEDULE_FILE)
    videos = recordings()
    schedule = Schedule(
        sessions=tuple(_session(item, videos.get(item["code"], "")) for item in data.get("sessions", [])),
        rooms=tuple(data.get("rooms", [])),
        source=data.get("source", "featured"),
    )
    _built = (key, schedule)
    return schedule


def event_phase(now: dt.datetime | None = None) -> str:
    """ "before", "during" or "after" the conference, in Innsbruck's time."""
    today = timezone.localdate(now or timezone.now())
    if today < EVENT_START:
        return "before"
    if today <= EVENT_END:
        return "during"
    return "after"


SPRINTS_START = dt.date(2027, 2, 20)


def event_day(now: dt.datetime | None = None) -> dict | None:
    """Which day of the conference it is in Innsbruck, for the companion's header; None outside it.

    {"number": 2, "of": 5, "date": date(2027, 2, 18), "kind": "Conference"}
    """
    today = timezone.localdate(now or timezone.now())
    if not EVENT_START <= today <= EVENT_END:
        return None
    return {
        "number": (today - EVENT_START).days + 1,
        "of": (EVENT_END - EVENT_START).days + 1,
        "date": today,
        "kind": "Sprints" if today >= SPRINTS_START else "Conference",
    }


def doors_open() -> dt.datetime:
    return timezone.make_aware(dt.datetime.combine(EVENT_START, DOORS_OPEN))
