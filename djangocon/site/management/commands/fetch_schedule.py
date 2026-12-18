"""Pull the programme from pretalx into ``content/schedule.json``.

    python manage.py fetch_schedule              # or: just schedule
    python manage.py fetch_schedule --no-images  # JSON only

Run it whenever the programme changes in pretalx, review the diff, commit.
It writes three things, all of them committed:

    content/schedule.json             the sessions, rooms, speakers and breaks
    static/images/speakers/<code>.webp  speaker photos, resized; served from
                                      our domain so visitors' browsers never
                                      call pretalx, and cached for offline use
    static/images/og/talks/<code>.png the share card for each session

Once pretalx publishes the schedule, its frab-compatible JSON export is the
source, with the breaks (registration, lunch, lightning talks) taken from the
REST API's slots, since the export leaves them out. The API could not stand
in for the export: without an organiser's token it does not say which
sessions must not be recorded. Nor for the featured page: until a schedule is
published it lists no sessions at all to a caller without a token. Until then
the only public listing is the "featured" page, which has
no times, rooms or photos; it is read as HTML, and the site shows those
sessions as a list instead of a timetable.

The photos and cards need Pillow, which is only in requirements/local.txt.
"""

import datetime as dt
import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.utils import timezone
from django.utils.text import slugify

from djangocon.site.utils.content import content_dir
from djangocon.site.utils.content import load_json
from djangocon.site.utils.event import get_event
from djangocon.site.utils.schedule import SCHEDULE_FILE
from djangocon.site.utils.schedule import get_schedule

TIMEOUT = 30
API_PAGE_SIZE = 50
API_MAX_PAGES = 20
MIN_EXTRA_MINUTES = 10
PAUSE = re.compile(r"\b(break|coffee|lunch)\b", re.IGNORECASE)
STATIC = Path(settings.APPS_DIR) / "static"
AVATAR_DIR = STATIC / "images" / "speakers"
CARD_DIR = STATIC / "images" / "og" / "talks"
AVATAR_SIZE = 320
THUMB_SIZE = 64


def _get(url: str) -> bytes | None:
    """The body at ``url``, or None for a 404 (pretalx's answer for "not published yet")."""
    if not url.startswith("https://"):
        msg = f"refusing a non-https URL: {url}"
        raise CommandError(msg)
    user_agent = f"djangocon-eu-website (+{get_event().site}/)"
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:  # noqa: PLR2004
            return None
        raise


def from_export(data: dict) -> dict:
    """Normalise pretalx's frab-style schedule.json."""
    conference = data["schedule"]["conference"]
    rooms = [room["name"] for room in conference.get("rooms", [])]
    sessions = []
    for day in conference["days"]:
        for room_talks in day["rooms"].values():
            sessions.extend(
                {
                    "code": talk["code"],
                    "title": talk["title"].strip(),
                    "type": talk.get("type") or "",
                    "track": talk.get("track") or "",
                    "abstract": (talk.get("abstract") or "").strip(),
                    "description": (talk.get("description") or "").strip(),
                    "room": talk.get("room") or "",
                    "start": talk["date"],
                    "end": talk.get("end") or "",
                    "url": talk.get("url") or "",
                    "do_not_record": bool(talk.get("do_not_record")),
                    "speakers": [
                        {
                            "code": person.get("code", ""),
                            "name": (person.get("public_name") or person.get("name") or "").strip(),
                            "biography": (person.get("biography") or "").strip(),
                            "avatar_url": person.get("avatar") or "",
                        }
                        for person in talk.get("persons", [])
                    ],
                }
                for talk in room_talks
            )
    return {"source": "schedule", "version": data["schedule"].get("version", ""), "rooms": rooms, "sessions": sessions}


def _local(value: str) -> str:
    """A pretalx timestamp in Innsbruck time, the way the frab export writes the sessions'."""
    return dt.datetime.fromisoformat(value).astimezone(timezone.get_default_timezone()).isoformat()


def api_url(event_url: str) -> str:
    """https://pretalx.example/my-event/ -> https://pretalx.example/api/events/my-event/"""
    parts = urlsplit(event_url)
    return f"{parts.scheme}://{parts.netloc}/api/events/{parts.path.strip('/')}/"


def extras_from_slots(slots: list[dict]) -> list[dict]:
    """The breaks among the API's slots: registration, lunch, lightning talks.

    The frab export only lists submissions, so these come from the REST API
    (https://docs.pretalx.org/api/), where a break is a slot with no
    ``submission`` and its title in ``description``. pretalx makes every break
    belong to a room, which says nothing about where lunch is, so the room is
    dropped. The five-minute changeovers between talks are left out too: on a
    timetable they are only noise.

    ``kind`` is "break" when the title says break, coffee or lunch, and
    "event" otherwise (see ``Extra`` in utils/schedule.py).
    """
    extras = []
    for entry in slots:
        if entry.get("submission") or not (entry.get("start") and entry.get("end")):
            continue
        title = entry.get("description") or ""
        if isinstance(title, dict):
            title = title.get("en") or next(iter(title.values()), "")
        title = " ".join(str(title).split())
        start, end = _local(entry["start"]), _local(entry["end"])
        minutes = (dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(start)).total_seconds() / 60
        if not title or minutes < MIN_EXTRA_MINUTES:
            continue
        kind = "break" if PAUSE.search(title) else "event"
        extras.append({"title": title, "start": start, "end": end, "kind": kind})
    return sorted(extras, key=lambda extra: (extra["start"], extra["title"].casefold()))


class FeaturedParser(HTMLParser):
    """Reads the sessions out of pretalx's public /featured/ page.

    Each one is a <section> holding an <a href=".../talk/CODE/">“Title”</a>,
    a <small> with "Speaker, Speaker; <i>Type</i>", then the abstract's
    paragraphs.
    """

    TALK_HREF = re.compile(r"/talk/(?P<code>[A-Z0-9]+)/$")

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.sessions: list[dict] = []
        self.current: dict | None = None
        self.field: str | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "section":
            self.current = {"code": "", "title": "", "who": "", "type": "", "paragraphs": []}
        elif self.current is None:
            return
        elif tag == "a" and (match := self.TALK_HREF.search(attrs.get("href") or "")):
            self.current["code"] = match["code"]
            self.field = "title"
        elif tag == "small":
            self.field = "who"
        elif tag == "i" and self.field == "who":
            self.field = "type"
        elif tag == "p":
            self.current["paragraphs"].append("")
            self.field = "paragraphs"

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if tag in {"a", "small", "i"} and self.field in {"title", "who", "type"}:
            self.field = "who" if tag == "i" else None
        if tag == "section":
            self._finish()

    def handle_data(self, data):
        if self.current is None or self.field is None:
            return
        if self.field == "paragraphs":
            self.current["paragraphs"][-1] += data
        else:
            self.current[self.field] += data

    def _finish(self):
        current, self.current, self.field = self.current, None, None
        if not current or not current["code"]:
            return
        names = current["who"].strip().rstrip(";").strip()
        paragraphs = [" ".join(p.split()) for p in current["paragraphs"]]
        self.sessions.append(
            {
                "code": current["code"],
                "title": current["title"].strip().strip('“”"').strip(),
                "type": current["type"].strip(),
                "track": "",
                "abstract": "\n\n".join(p for p in paragraphs if p),
                "description": "",
                "room": "",
                "start": "",
                "end": "",
                "url": f"{self.base_url}talk/{current['code']}/",
                "do_not_record": False,
                "speakers": [{"code": "", "name": name.strip()} for name in names.split(",") if name.strip()],
            }
        )


def from_featured(page: str, base_url: str) -> dict:
    parser = FeaturedParser(base_url)
    parser.feed(page)
    return {"source": "featured", "version": "", "rooms": [], "sessions": parser.sessions}


class SpeakersParser(HTMLParser):
    """Reads the speakers off a session's public pretalx page (/talk/CODE/).

    The featured list only names the speakers; their bios and photos are on
    each session's own page, one <div class="pretalx-session"> per speaker:
    the photo, then <div class="title"> with the name and
    <div class="abstract"> with the bio's paragraphs. pretalx shows a generic
    avatar.svg for speakers without a photo, which is skipped.
    """

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.speakers: list[dict] = []
        self.current: dict | None = None
        self.field: str | None = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "div" and "pretalx-session" in classes:
            self.current = {"name": "", "paragraphs": [], "avatar_url": ""}
            self.depth = 1
            return
        if self.current is None:
            return
        if tag == "div":
            self.depth += 1
            if "title" in classes:
                self.field = "name"
            elif "abstract" in classes:
                self.field = "paragraphs"
        elif tag == "img" and (src := attrs.get("src")) and not src.endswith(".svg"):
            self.current["avatar_url"] = urljoin(self.base_url, src)
        elif tag == "p" and self.field == "paragraphs":
            self.current["paragraphs"].append("")

    def handle_endtag(self, tag):
        if self.current is None or tag != "div":
            return
        self.depth -= 1
        if self.field == "name":
            self.field = None
        if self.depth == 1:
            self.field = None
        if self.depth == 0:
            current, self.current = self.current, None
            paragraphs = [" ".join(p.split()) for p in current["paragraphs"]]
            name = " ".join(current["name"].split())
            if name:
                self.speakers.append(
                    {
                        "name": name,
                        "biography": "\n\n".join(p for p in paragraphs if p),
                        "avatar_url": current["avatar_url"],
                    }
                )

    def handle_data(self, data):
        if self.current is None or self.field is None:
            return
        if self.field == "name":
            self.current["name"] += data
        else:
            if not self.current["paragraphs"]:
                self.current["paragraphs"].append("")
            self.current["paragraphs"][-1] += data


def speakers_from_talk_page(page: str, base_url: str) -> list[dict]:
    parser = SpeakersParser(base_url)
    parser.feed(page)
    return parser.speakers


class Command(BaseCommand):
    help = "Fetch the programme from pretalx into content/schedule.json, with speaker photos and share cards."

    def add_arguments(self, parser):
        parser.add_argument(
            "--event-url",
            default=settings.PRETALX_EVENT_URL,
            help="The pretalx event, e.g. https://pretalx.evolutio.pt/djangocon-europe-2027/",
        )
        parser.add_argument("--no-images", action="store_true", help="Skip the speaker photos and share cards.")

    def handle(self, *args, event_url, no_images, **options):
        base = event_url.rstrip("/") + "/"
        export = _get(f"{base}schedule/export/schedule.json")
        if export is not None:
            data = from_export(json.loads(export))
            self.stdout.write(f"Schedule version {data['version'] or '?'} is published.")
            data["extras"] = self._extras(base)
        else:
            featured = _get(f"{base}featured/")
            if featured is None:
                msg = f"pretalx has neither a schedule nor featured sessions at {base}"
                raise CommandError(msg)
            data = from_featured(featured.decode("utf-8"), base)
            self.stdout.write("No schedule published yet; using the featured sessions.")
            self._speaker_details(data, base)
        if not data["sessions"]:
            msg = "pretalx returned no sessions; leaving content/schedule.json as it is."
            raise CommandError(msg)

        if not no_images:
            self._avatars(data)
        for session in data["sessions"]:
            for speaker in session["speakers"]:
                speaker.pop("avatar_url", None)
                speaker.setdefault("avatar", "")
                speaker.setdefault("avatar_thumb", "")
                speaker.setdefault("biography", "")

        self._write(data)
        if not no_images:
            self._cards()
        self.stdout.write(self.style.SUCCESS(f"{len(data['sessions'])} sessions written to content/{SCHEDULE_FILE}."))

    def _extras(self, base: str) -> list[dict]:
        """The breaks from pretalx's API, or the ones already in schedule.json if it will not give them.

        Unfiltered, the slots endpoint lists the latest published schedule,
        and it answers without a token. If an instance stops doing that, or is
        down for this one call, keeping the breaks we have beats both failing
        the whole fetch and an automatic PR that quietly takes lunch off the
        timetable.
        """
        try:
            slots = self._slots(base)
        except (urllib.error.URLError, ValueError, KeyError) as error:
            self.stderr.write(f"Could not read the breaks from the pretalx API ({error}).")
            slots = None
        if slots is None:
            self.stderr.write("Keeping the breaks already in schedule.json.")
            if (content_dir() / SCHEDULE_FILE).exists():
                return load_json(SCHEDULE_FILE).get("extras", [])
            return []
        extras = extras_from_slots(slots)
        self.stdout.write(f"{len(extras)} breaks and other extras.")
        return extras

    def _slots(self, base: str) -> list[dict] | None:
        """Every slot of the published schedule, following the API's pages; None if there is no such endpoint."""
        url = f"{api_url(base)}slots/?lang=en&page_size={API_PAGE_SIZE}"
        slots = []
        for _ in range(API_MAX_PAGES):
            page = _get(url)
            if page is None:
                return None
            data = json.loads(page)
            slots += data["results"]
            url = data.get("next")
            if not url:
                break
        return slots

    def _speaker_details(self, data: dict, base: str) -> None:
        """Fill in the bios and photos the featured list leaves out, from each session's page."""
        for session in data["sessions"]:
            page = _get(session["url"])
            if page is None:
                continue
            listed = speakers_from_talk_page(page.decode("utf-8"), base)
            by_name = {s["name"]: s for s in listed}
            for index, speaker in enumerate(session["speakers"]):
                positional = listed[index] if len(listed) == len(session["speakers"]) else {}
                details = by_name.get(speaker["name"], positional)
                speaker["biography"] = details.get("biography", "")
                speaker["avatar_url"] = details.get("avatar_url", "")

    def _avatars(self, data: dict) -> None:
        from PIL import Image  # noqa: PLC0415
        from PIL import ImageOps  # noqa: PLC0415

        AVATAR_DIR.mkdir(parents=True, exist_ok=True)
        wanted = set()
        for session in data["sessions"]:
            for speaker in session["speakers"]:
                url, key = speaker.get("avatar_url"), speaker.get("code") or slugify(speaker["name"])
                if not url or not key:
                    continue
                out = AVATAR_DIR / f"{key}.webp"
                thumb = AVATAR_DIR / f"{key}-{THUMB_SIZE}.webp"
                wanted.update((out.name, thumb.name))
                if not out.exists():
                    body = _get(url)
                    try:
                        image = Image.open(BytesIO(body or b"")).convert("RGB")
                    except (OSError, ValueError):
                        self.stderr.write(f"Skipped the photo of {speaker['name']}: not an image Pillow can read.")
                        continue
                    ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE)).save(out, "WEBP", quality=80, method=6)
                if not thumb.exists():
                    with Image.open(out) as photo:
                        photo.resize((THUMB_SIZE, THUMB_SIZE), Image.Resampling.LANCZOS).save(
                            thumb, "WEBP", quality=80, method=6
                        )
                speaker["avatar"] = out.relative_to(STATIC).as_posix()
                speaker["avatar_thumb"] = thumb.relative_to(STATIC).as_posix()
        self._prune(AVATAR_DIR, wanted, "*.webp")

    def _cards(self) -> None:
        from PIL import features  # noqa: PLC0415

        from djangocon.site.utils.cards import draw_card  # noqa: PLC0415

        if not features.check("raqm"):
            self.stderr.write(
                "Pillow has no raqm here (install libfribidi0, or rebuild with `just build`): "
                "the share cards will not match the committed ones."
            )
        schedule = get_schedule()
        for session in schedule.sessions:
            draw_card(session, STATIC / session.card)
        self._prune(CARD_DIR, {Path(s.card).name for s in schedule.sessions}, "*")
        self.stdout.write(f"Drew {len(schedule.sessions)} share cards.")

    def _prune(self, directory: Path, keep: set[str], pattern: str) -> None:
        """Delete files for sessions or speakers that are no longer in the programme."""
        for path in directory.glob(pattern):
            if path.name not in keep:
                path.unlink()
                self.stdout.write(f"Removed {path.relative_to(STATIC)}")

    def _write(self, data: dict) -> None:
        data["sessions"].sort(key=lambda s: (s["start"], s["title"].casefold()))
        document = {
            "_comment": (
                "Written by `manage.py fetch_schedule` from pretalx -- edit the programme there, not here. "
                "'source' is 'featured' until pretalx publishes the schedule."
            ),
            **data,
        }
        path = content_dir() / SCHEDULE_FILE
        path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
