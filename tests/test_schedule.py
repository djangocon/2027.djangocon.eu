"""The programme: pretalx import, schedule pages, calendar feed and the live home page."""

import datetime as dt
import json
import re
import shutil
from html import unescape
from http import HTTPStatus
from pathlib import Path

import pytest
from django.test import Client
from django.utils import timezone
from django.utils.text import slugify

from djangocon.site.management.commands.fetch_schedule import api_url
from djangocon.site.management.commands.fetch_schedule import extras_from_slots
from djangocon.site.management.commands.fetch_schedule import from_export
from djangocon.site.management.commands.fetch_schedule import from_featured
from djangocon.site.management.commands.fetch_schedule import speakers_from_talk_page
from djangocon.site.templatetags.schedule_tags import initials
from djangocon.site.templatetags.schedule_tags import live_sessions
from djangocon.site.templatetags.schedule_tags import pretalx_markdown
from djangocon.site.utils import ics
from djangocon.site.utils.content import content_dir
from djangocon.site.utils.event import get_event
from djangocon.site.utils.schedule import EXTRAS_FILE
from djangocon.site.utils.schedule import Schedule
from djangocon.site.utils.schedule import Session
from djangocon.site.utils.schedule import Speaker
from djangocon.site.utils.schedule import event_phase
from djangocon.site.utils.schedule import get_schedule
from djangocon.site.views import HOME_FEATURED
from djangocon.site.views import featured_today

FEATURED_PAGE = """
<a class=header-tab href=/djc/talk/>Sessions</a>
<article id=featured-talks>
<section><h3 class=talk-title><div><a href=/djc/talk/AAA111/> “Testing &amp; you” </a></div>
<small class=text-muted> Ada Lovelace, Grace Hopper; <i>Workshop</i> </small></h3>
<p><p>First <code>paragraph</code>.<p>Second one.<hr></section>
<section><h3 class=talk-title><div><a href=/djc/talk/BBB222/> “Solo” </a></div>
<small class=text-muted> Alan Turing; <i>Talk</i> </small></h3><p><p>Abstract.</section>
</article>
"""


def _talk(code, start, end, room, title, **extra):
    return {
        "code": code,
        "title": title,
        "type": "Talk",
        "date": start,
        "end": end,
        "room": room,
        "abstract": "About it.",
        "url": f"https://pretalx.example/talk/{code}/",
        "persons": [{"code": f"P{code}", "public_name": f"Speaker {code}", "biography": "Bio", "avatar": ""}],
        **extra,
    }


EXPORT = {
    "schedule": {
        "version": "1.0",
        "conference": {
            "rooms": [{"name": "MAIN HALL"}, {"name": "SMALL ROOM"}],
            "days": [
                {
                    "rooms": {
                        "MAIN HALL": [
                            _talk(
                                "KEY001", "2027-02-17T09:00:00+01:00", "2027-02-17T10:00:00+01:00", "MAIN HALL", "Key"
                            ),
                            _talk(
                                "TLK002", "2027-02-17T10:30:00+01:00", "2027-02-17T11:00:00+01:00", "MAIN HALL", "Two"
                            ),
                        ],
                        "SMALL ROOM": [
                            _talk(
                                "WRK003",
                                "2027-02-17T10:30:00+01:00",
                                "2027-02-17T12:00:00+01:00",
                                "SMALL ROOM",
                                "Workshop, with; commas",
                                do_not_record=True,
                                description="  What we cover:\n\n1. **Setup**\n2. `manage.py` tricks\n",
                            ),
                        ],
                    },
                },
                {
                    "rooms": {
                        "MAIN HALL": [
                            _talk(
                                "TLK004", "2027-02-18T09:00:00+01:00", "2027-02-18T09:30:00+01:00", "MAIN HALL", "Day2"
                            ),
                        ],
                    },
                },
            ],
        },
    },
}


SLOTS = [
    {"start": "2027-02-17T07:30:00Z", "end": "2027-02-17T09:00:00+01:00", "description": {"en": "Registration"}},
    {"start": "2027-02-17T09:00:00+01:00", "end": "2027-02-17T10:00:00+01:00", "submission": "KEY001"},
    {"start": "2027-02-17T10:00:00+01:00", "end": "2027-02-17T10:05:00+01:00", "description": "Break"},
    {"start": "2027-02-17T12:00:00+01:00", "end": "2027-02-17T13:30:00+01:00", "description": "  Lunch "},
    {"start": "2027-02-17T10:05:00+01:00", "end": "2027-02-17T10:30:00+01:00", "description": "Coffee Break"},
    {"start": "2027-02-17T16:45:00+01:00", "end": "2027-02-17T17:30:00+01:00", "description": "Lightning Talks"},
]

SPRINTS = {
    "title": "Sprints",
    "start": "2027-02-20T09:00",
    "end": "2027-02-20T18:00",
    "url": "/information/sprints/",
}


def _content_with_schedule(tmp_path, settings, data: dict, extras: tuple[dict, ...] = ()) -> Path:
    """A copy of the content tree with ``data`` as schedule.json and only ``extras`` written by hand."""
    root = tmp_path / "content"
    shutil.copytree(content_dir(), root)
    (root / "schedule.json").write_text(json.dumps(data), encoding="utf-8")
    (root / EXTRAS_FILE).write_text(json.dumps({"extras": list(extras)}), encoding="utf-8")
    settings.CONTENT_DIR = root
    return root


def _exported() -> dict:
    data = from_export(EXPORT)
    for session in data["sessions"]:
        for speaker in session["speakers"]:
            speaker.pop("avatar_url")
            speaker["avatar"] = ""
    return data


@pytest.fixture
def released(tmp_path, settings):
    """A copy of the content tree with a published timetable in schedule.json."""
    return _content_with_schedule(tmp_path, settings, _exported())


@pytest.fixture
def with_extras(tmp_path, settings):
    """The published timetable with pretalx's breaks in it, and the sprints written by hand."""
    data = {**_exported(), "extras": extras_from_slots(SLOTS)}
    return _content_with_schedule(tmp_path, settings, data, extras=(SPRINTS,))


@pytest.fixture
def unreleased(tmp_path, settings):
    """A copy of the content tree with only the featured talks in schedule.json."""
    return _content_with_schedule(tmp_path, settings, from_featured(FEATURED_PAGE, "https://pretalx.example/djc/"))


class TestPretalxImport:
    def test_reads_the_featured_page(self):
        data = from_featured(FEATURED_PAGE, "https://pretalx.example/djc/")
        assert data["source"] == "featured"
        first, second = data["sessions"]
        assert first["code"] == "AAA111"
        assert first["title"] == "Testing & you"
        assert first["type"] == "Workshop"
        assert [s["name"] for s in first["speakers"]] == ["Ada Lovelace", "Grace Hopper"]
        assert first["abstract"] == "First paragraph.\n\nSecond one."
        assert first["description"] == ""
        assert first["url"] == "https://pretalx.example/djc/talk/AAA111/"
        assert first["start"] == ""
        assert second["speakers"] == [{"code": "", "name": "Alan Turing"}]

    def test_reads_bios_and_photos_off_the_session_page(self):
        page = """
        <main><section class=abstract><p>Not a bio.</section>
        <div class=pretalx-session><div class="pretalx-session-time-box avatar"><div class=avatar-wrapper>
        <img src=/media/avatars/ada.jpg></div></div><div class=pretalx-session-info>
        <div class=title>Ada  Lovelace</div><div class=abstract><p>First.<p>Second &amp; last.</div></div></div>
        <div class=pretalx-session><div class=avatar-wrapper><img src=/djc/speaker/avatar.svg></div>
        <div class=pretalx-session-info><div class=title>Grace Hopper</div></div></div></main>
        """
        ada, grace = speakers_from_talk_page(page, "https://pretalx.example/djc/")
        assert ada == {
            "name": "Ada Lovelace",
            "biography": "First.\n\nSecond & last.",
            "avatar_url": "https://pretalx.example/media/avatars/ada.jpg",
        }
        assert grace == {"name": "Grace Hopper", "biography": "", "avatar_url": ""}

    def test_reads_the_published_schedule(self):
        data = from_export(EXPORT)
        assert data["source"] == "schedule"
        assert data["rooms"] == ["MAIN HALL", "SMALL ROOM"]
        assert {s["code"] for s in data["sessions"]} == {"KEY001", "TLK002", "WRK003", "TLK004"}
        workshop = next(s for s in data["sessions"] if s["code"] == "WRK003")
        assert workshop["do_not_record"] is True
        assert workshop["speakers"][0]["name"] == "Speaker WRK003"
        assert workshop["description"] == "What we cover:\n\n1. **Setup**\n2. `manage.py` tricks"
        assert next(s for s in data["sessions"] if s["code"] == "TLK002")["description"] == ""


class TestPretalxMarkdown:
    def test_renders_lists_emphasis_and_code(self):
        html = pretalx_markdown("Intro\nsame paragraph\n\n- **one**\n- `two`")
        assert html == (
            "<p>Intro<br />\nsame paragraph</p>\n<ul>\n<li><strong>one</strong></li>\n<li><code>two</code></li>\n</ul>"
        )

    def test_raw_html_is_shown_as_text(self):
        html = pretalx_markdown('<script>alert(1)</script>\n\nHi <img src=x onerror="alert(1)">')
        assert "<script" not in html
        assert "<img" not in html
        assert "&lt;script&gt;" in html

    def test_links_only_to_the_web_or_email(self):
        assert pretalx_markdown("[docs](https://djangoproject.com/)") == (
            '<p><a href="https://djangoproject.com/" rel="nofollow noopener">docs</a></p>'
        )
        assert pretalx_markdown("[x](javascript:alert(1))") == "<p><a>x</a></p>"
        assert pretalx_markdown("[x]( JavaScript:alert(1))") == "<p><a>x</a></p>"

    def test_no_images(self):
        assert "<img" not in pretalx_markdown("![tracker](https://example.com/pixel.png)")

    def test_headings_stay_below_the_page_title(self):
        assert pretalx_markdown("# Outline\n\n### Detail") == "<h3>Outline</h3>\n<h5>Detail</h5>"

    def test_empty(self):
        assert pretalx_markdown("") == ""


@pytest.mark.usefixtures("released")
class TestSchedule:
    def test_groups_sessions_by_day_and_start(self):
        schedule = get_schedule()
        assert schedule.is_released
        assert [day.date for day in schedule.days] == [dt.date(2027, 2, 17), dt.date(2027, 2, 18)]
        slots = schedule.days[0].slots
        assert [len(slot.cells) for slot in slots] == [1, 2]
        assert [(cell.column, cell.session.code) for cell in slots[1].cells] == [(1, "TLK002"), (2, "WRK003")]

    def test_page_is_a_timetable(self, client: Client):
        html = client.get("/talks/schedule/").content.decode()
        assert 'id="day-wed"' in html
        assert 'class="room-2"' in html
        assert 'href="/talks/WRK003/"' in html
        assert 'data-start="2027-02-17T10:30:00+01:00"' in html

    def test_talk_page_has_its_own_share_card(self, client: Client):
        html = client.get("/talks/WRK003/").content.decode()
        assert '<h1 class="talk-title">Workshop, with; commas</h1>' in html
        assert "images/og/talks/WRK003.png" in html
        assert '<meta property="og:image:type"\n          content="image/png" />' in html
        assert 'property="og:title"' in html
        assert "Not recorded" in html
        assert html.count("<h1") == 1

    def test_talk_page_shows_the_abstract_and_the_description(self, client: Client):
        html = client.get("/talks/WRK003/").content.decode()
        assert "<p>About it.</p>" in html
        assert "<li><strong>Setup</strong></li>" in html
        assert "<li><code>manage.py</code> tricks</li>" in html

    def test_unknown_talk_is_404(self, client: Client):
        assert client.get("/talks/NOPE99/").status_code == HTTPStatus.NOT_FOUND

    def test_talks_are_in_the_sitemap(self, client: Client):
        assert "/talks/KEY001/" in client.get("/sitemap.xml").content.decode()


@pytest.mark.usefixtures("released")
class TestCalendar:
    def test_whole_programme(self, client: Client):
        response = client.get("/talks/schedule.ics")
        assert response["Content-Type"].startswith("text/calendar")
        body = response.content.decode()
        assert body.count("BEGIN:VEVENT") == len(get_schedule().scheduled)
        assert "\r\n" in body
        assert "DTSTART:20270217T080000Z" in body
        assert r"SUMMARY:Workshop\, with\; commas" in body

    def test_only_the_picked_sessions(self, client: Client):
        body = client.get("/talks/schedule.ics?talks=TLK002,GONE00").content.decode()
        assert body.count("BEGIN:VEVENT") == 1
        assert "UID:TLK002@2027.djangocon.eu" in body
        assert "X-WR-CALNAME:My DjangoCon Europe 2027" in body

    def test_lines_are_folded_at_75_octets(self):
        line = "DESCRIPTION:" + "ř" * 100
        for part in ics.fold(line).split("\r\n"):
            assert len(part.encode()) <= ics.LINE_LIMIT

    def test_can_be_subscribed_to_or_downloaded(self, client: Client):
        """A subscription is what carries a room change to a calendar; a download is a copy."""
        html = client.get("/talks/schedule/").content.decode()
        assert 'href="webcal://testserver/talks/schedule.ics"' in html
        assert re.search(r'<a href="/talks/schedule\.ics" data-calendar download>', html)


class TestBreaksFromPretalx:
    def test_api_address_follows_the_event_address(self):
        assert api_url("https://pretalx.example/djc-2027/") == "https://pretalx.example/api/events/djc-2027/"

    def test_keeps_the_slots_that_are_not_sessions(self):
        titles = [extra["title"] for extra in extras_from_slots(SLOTS)]
        assert titles == ["Registration", "Coffee Break", "Lunch", "Lightning Talks"]

    def test_leaves_out_the_changeovers(self):
        assert "Break" not in [extra["title"] for extra in extras_from_slots(SLOTS)]

    def test_times_are_written_in_innsbruck_time(self):
        registration = extras_from_slots(SLOTS)[0]
        assert registration["start"] == "2027-02-17T08:30:00+01:00"
        assert registration["end"] == "2027-02-17T09:00:00+01:00"

    def test_tells_a_pause_from_something_to_turn_up_to(self):
        kinds = {extra["title"]: extra["kind"] for extra in extras_from_slots(SLOTS)}
        assert kinds == {
            "Registration": "event",
            "Coffee Break": "break",
            "Lunch": "break",
            "Lightning Talks": "event",
        }


@pytest.mark.usefixtures("with_extras")
class TestExtras:
    """Breaks, registration and the sprints: on the timetable, and the ones worth it in the calendar."""

    def test_take_their_place_among_the_sessions(self):
        first_day = get_schedule().days[0]
        rows = [
            (
                f"{timezone.localtime(slot.start):%H:%M}",
                [e.title for e in slot.extras],
                [c.session.code for c in slot.cells],
            )
            for slot in first_day.slots
        ]
        assert rows == [
            ("08:30", ["Registration"], []),
            ("09:00", [], ["KEY001"]),
            ("10:05", ["Coffee Break"], []),
            ("10:30", [], ["TLK002", "WRK003"]),
            ("12:00", ["Lunch"], []),
            ("16:45", ["Lightning Talks"], []),
        ]

    def test_a_day_with_no_sessions_is_still_a_day(self):
        days = [day.date for day in get_schedule().days]
        assert days == [dt.date(2027, 2, 17), dt.date(2027, 2, 18), dt.date(2027, 2, 20)]

    def test_page_shows_them_across_the_rooms(self, client: Client):
        html = client.get("/talks/schedule/").content.decode()
        assert html.count('<div class="room-all">') == len(get_schedule().extras)
        assert 'id="day-sat"' in html
        assert 'href="#day-wed"' in html
        assert 'href="#day-sat"' not in html, "a day of extras only gets no chip: five would wrap the toolbar"
        assert '<a href="/information/sprints/">Sprints</a>' in html
        assert re.search(
            r'class="schedule-extra schedule-extra--break"\s+data-start="2027-02-17T12:00:00\+01:00"', html
        )

    def test_whole_programme_has_them_but_not_the_breaks(self, client: Client):
        body = client.get("/talks/schedule.ics").content.decode()
        schedule = get_schedule()
        assert body.count("BEGIN:VEVENT") == len(schedule.scheduled) + 3
        for title in ("Registration", "Lightning Talks", "Sprints"):
            assert f"SUMMARY:{title}\r\n" in body
        assert "Lunch" not in body
        assert "UID:sprints-20270220T0800@2027.djangocon.eu" in body
        assert "URL:https://2027.djangocon.eu/information/sprints/" in body

    def test_a_persons_picks_are_only_their_picks(self, client: Client):
        body = client.get("/talks/schedule.ics?talks=TLK002").content.decode()
        assert body.count("BEGIN:VEVENT") == 1

    def test_somewhere_else_is_the_calendar_entrys_location(self, settings):
        party = {"title": "Party", "start": "2027-02-18T19:00", "end": "2027-02-18T23:00", "where": "Stiftskeller"}
        (settings.CONTENT_DIR / EXTRAS_FILE).write_text(json.dumps({"extras": [party]}), encoding="utf-8")
        schedule = get_schedule()
        body = ics.calendar([], name="Test", stamp=timezone.now(), extras=schedule.calendar_extras)
        assert "LOCATION:Stiftskeller\r\n" in body


def test_breaks_stay_on_the_page_while_filtering():
    """A filter hides the sessions that do not match, and the days left with none; not the day's breaks."""
    css = " ".join(Path("djangocon/static/css/project.css").read_text(encoding="utf-8").split())
    assert ".schedule-slot-sessions > :not(.room-all):not(:has(.session-card:not(.is-out)))" in css
    assert ".schedule-slot:not(:has(.session-card:not(.is-out), .schedule-extra))" in css
    assert ".schedule-day:not(:has(.session-card:not(.is-out)))" in css


class TestCommittedExtras:
    """content/schedule_extras.json is written by hand: a typo should fail here, not on the site."""

    def test_every_entry_has_a_title_and_falls_within_the_conference(self):
        event = get_event()
        for extra in get_schedule().extras:
            assert extra.title
            assert extra.start < extra.end, extra.title
            assert event.start <= timezone.localtime(extra.start).date() <= event.end, extra.title
            assert timezone.localtime(extra.end).date() <= event.end, extra.title
            assert extra.kind in {"break", "event"}, extra.title
            assert not extra.url or extra.url.startswith(("/", "https://")), extra.title

    def test_links_to_pages_of_the_site_resolve(self, client: Client):
        for url in {extra.url for extra in get_schedule().extras if extra.url.startswith("/")}:
            assert client.get(url).status_code == HTTPStatus.OK, url


class TestCommittedSchedule:
    """The committed schedule.json: pretalx's featured list, then the published timetable.

    The Schedule workflow runs these against what it just fetched, so they must
    pass in both states, or the timetable's release would never open a PR.
    """

    def test_schedule_page_lists_them(self, client: Client):
        schedule = get_schedule()
        html = client.get("/talks/schedule/").content.decode()
        assert schedule.sessions, "content/schedule.json should hold the sessions"
        layout = "schedule--timetable" if schedule.is_released else 'class="session-grid"'
        assert layout in html
        assert f'href="/talks/{schedule.sessions[0].code}/"' in html

    def test_every_session_has_a_share_card(self):
        static = Path("djangocon/static")
        missing = [s.code for s in get_schedule().sessions if not (static / s.card).exists()]
        assert not missing, "run `just schedule` to draw them"

    def test_home_shows_a_different_six_each_day(self):
        schedule = get_schedule()
        monday = featured_today(schedule, dt.date(2026, 12, 7))
        assert len(monday) == HOME_FEATURED
        assert monday == featured_today(schedule, dt.date(2026, 12, 7))
        assert monday != featured_today(schedule, dt.date(2026, 12, 8))


class TestEventPhase:
    @pytest.mark.parametrize(
        ("moment", "phase"),
        [
            ("2027-02-16T23:59", "before"),
            ("2027-02-17T00:00", "during"),
            ("2027-02-21T23:59", "during"),
            ("2027-02-22T00:00", "after"),
        ],
    )
    def test_follows_innsbruck_dates(self, moment, phase):
        assert event_phase(timezone.make_aware(dt.datetime.fromisoformat(moment))) == phase

    @pytest.mark.parametrize(
        ("moment", "text"),
        [
            ("2026-12-08T12:00", "Grab your ticket now"),
            ("2027-02-18T11:00", "Live from"),
            ("2027-03-01T11:00", "Thank you,"),
        ],
    )
    def test_home_hero_follows_the_phase(self, client: Client, settings, moment, text):
        settings.DEBUG = True
        assert text in client.get(f"/?now={moment}").content.decode()

    @pytest.mark.usefixtures("unreleased")
    def test_hero_links_the_talks_before_the_timetable(self, client: Client, settings):
        settings.DEBUG = True
        html = client.get("/?now=2026-12-08T12:00").content.decode()
        assert "hero-btn--ghost" in html
        assert "Browse the talks" in html
        assert "See the schedule" not in html

    @pytest.mark.parametrize("moment", ["2027-02-18T11:00", "2027-03-01T11:00"])
    def test_later_heroes_keep_the_height_with_an_inert_ghost(self, client: Client, settings, moment):
        """The invisible copy of the "before" hero that holds the height (modules/hero_before.html)."""
        settings.DEBUG = True
        html = client.get(f"/?now={moment}").content.decode()
        start = html.index('<div class="hero-ghost" aria-hidden="true">')
        ghost = html[start : html.index('<div class="hero-copy">', start)]
        assert "Five days of talks" in ghost
        for live in ("<h1", "<a ", "data-countdown", 'role="timer"'):
            assert live not in ghost

    def test_the_before_hero_has_no_ghost(self, client: Client, settings):
        settings.DEBUG = True
        assert "hero-ghost" not in client.get("/?now=2026-12-08T12:00").content.decode()

    @pytest.mark.usefixtures("released")
    @pytest.mark.parametrize(
        ("moment", "hero", "per_room"),
        [
            ("2027-02-17T08:00", ["KEY001", "TLK002", "WRK003"], ["KEY001", "WRK003"]),
            ("2027-02-17T10:30", ["TLK002", "WRK003", "TLK004"], ["TLK002", "TLK004", "WRK003"]),
            ("2027-02-17T11:00", ["WRK003", "TLK004"], ["TLK004", "WRK003"]),
            ("2027-02-20T11:00", [], []),
        ],
    )
    def test_live_sessions_puts_what_is_on_first(self, moment, hero, per_room):
        now = timezone.make_aware(dt.datetime.fromisoformat(moment))
        schedule = get_schedule()
        assert [item["session"].code for item in live_sessions(schedule, now, 3)] == hero
        assert [item["session"].code for item in live_sessions(schedule, now)] == per_room

    @pytest.mark.usefixtures("released")
    def test_live_hero_comes_with_its_cards(self, client: Client, settings):
        """Without them the fallback text flashes until project.js has run."""
        settings.DEBUG = True
        html = client.get("/?now=2027-02-17T10:30").content.decode()
        panel = html[html.index('data-live-now="3"') : html.index("Today's schedule")]
        text = " ".join(re.sub(r"<[^>]+>", " ", panel).split())
        assert panel.count("live-item--now") == 2  # noqa: PLR2004
        assert "On now Two Main Hall · Speaker TLK002" in text
        assert "Next · Thu 09:00 Day2" in text
        assert re.search(r"data-live-empty\s+hidden", panel)

    @pytest.mark.usefixtures("released")
    def test_live_hero_falls_back_when_the_talks_are_over(self, client: Client, settings):
        settings.DEBUG = True
        html = client.get("/?now=2027-02-20T11:00").content.decode()
        assert "The conference is on." in html
        assert "live-item--" not in html
        assert not re.search(r"data-live-empty\s+hidden", html)

    @pytest.mark.usefixtures("released")
    def test_hero_links_the_timetable_once_it_is_out(self, client: Client, settings):
        settings.DEBUG = True
        html = client.get("/?now=2026-12-08T12:00").content.decode()
        assert "See the schedule" in html
        assert "Browse the talks" not in html

    def test_now_override_is_ignored_in_production(self, client: Client, settings, monkeypatch):
        settings.DEBUG = False
        monkeypatch.setattr("django.utils.timezone.now", lambda: dt.datetime(2026, 12, 8, 11, 0, tzinfo=dt.UTC))
        html = client.get("/?now=2027-03-01T11:00").content.decode()
        assert "Thank you," not in html
        assert "data-now" not in html


class TestOffline:
    def test_service_worker_is_served_from_the_root(self, client: Client):
        response = client.get("/sw.js")
        assert response.status_code == HTTPStatus.OK
        assert response["Content-Type"].startswith("text/javascript")
        assert response["Cache-Control"] == "no-cache"
        assert '"/talks/schedule/"' in response.content.decode()

    def test_manifest_icons_exist_at_their_declared_sizes(self):
        from PIL import Image  # noqa: PLC0415

        favicons = Path("djangocon/static/images/favicons")
        manifest = json.loads((favicons / "site.webmanifest").read_text(encoding="utf-8"))
        purposes = set()
        for icon in manifest["icons"]:
            path = Path("djangocon") / icon["src"].lstrip("/")
            width, height = (int(n) for n in icon["sizes"].split("x"))
            assert Image.open(path).size == (width, height), icon["src"]
            purposes.add(icon.get("purpose", "any"))
        assert purposes == {"any", "maskable"}

    def test_maskable_icon_keeps_the_logo_in_the_safe_zone(self):
        """Android may crop a maskable icon to a circle of 80% of its width; nothing may sit outside it."""
        from PIL import Image  # noqa: PLC0415

        icon = Image.open("djangocon/static/images/favicons/maskable-512x512.png").convert("RGB")
        background = icon.getpixel((0, 0))
        radius = 0.4 * icon.width
        centre = icon.width / 2
        outside = [
            (x, y)
            for y in range(0, icon.height, 4)
            for x in range(0, icon.width, 4)
            if (x - centre) ** 2 + (y - centre) ** 2 > radius**2 and icon.getpixel((x, y)) != background
        ]
        assert not outside

    def test_install_button_is_on_the_schedule(self, client: Client):
        html = client.get("/talks/schedule/").content.decode()
        assert "data-install" in html
        assert "data-install-hint" in html

    def test_registered_only_outside_debug(self, client: Client, settings):
        settings.DEBUG = False
        assert 'data-sw="/sw.js"' in client.get("/").content.decode()
        settings.DEBUG = True
        assert "data-sw" not in client.get("/").content.decode()


def test_session_cards_use_the_small_speaker_photo():
    """Cards show photos at 32px; sending the 320px original wasted ~150 KB per schedule page."""
    from django.template.loader import render_to_string  # noqa: PLC0415

    from djangocon.site.utils.schedule import Session  # noqa: PLC0415
    from djangocon.site.utils.schedule import Speaker  # noqa: PLC0415

    speaker = Speaker(name="Ada", avatar="images/speakers/ada.webp", avatar_thumb="images/speakers/ada-64.webp")
    html = render_to_string(
        "modules/session_card.html", {"session": Session(code="AAA111", title="T", speakers=(speaker,))}
    )
    assert "images/speakers/ada-64.webp" in html
    assert "images/speakers/ada.webp" not in html


@pytest.mark.parametrize(
    ("name", "expected"),
    [("Ada Lovelace", "AL"), ("Hugo", "H"), ("Jean-Luc Picard", "JP"), ("Dr. Fabian Braun", "DB"), ("", "?")],
)
def test_initials(name, expected):
    assert initials(name) == expected


def test_badge_page_is_in_the_menu(client: Client):
    html = client.get("/information/badge/").content.decode()
    assert "data-badge" in html
    assert 'href="/information/badge/"' in html


class TestSpeakersPage:
    def test_lists_every_speaker_with_their_sessions(self, client: Client):
        schedule = get_schedule()
        html = client.get("/talks/speakers/").content.decode()
        for speaker, sessions in schedule.lineup:
            assert speaker.name in html
            for session in sessions:
                assert f'href="/talks/{session.code}/"' in html

    def test_a_speaker_with_two_sessions_is_listed_once(self, released):
        lineup = get_schedule().lineup
        names = [speaker.name for speaker, _ in lineup]
        assert len(names) == len(set(names))

    def test_is_in_the_talks_menu_and_the_sitemap(self, client: Client):
        assert 'href="/talks/speakers/"' in client.get("/").content.decode()
        assert "/talks/speakers/</loc>" in client.get("/sitemap.xml").content.decode()

    def test_links_every_speaker_to_their_own_page(self, client: Client):
        html = client.get("/talks/speakers/").content.decode()
        for profile in get_schedule().profiles:
            assert f'id="{profile.slug}"' in html
            assert f'href="/talks/speakers/{profile.slug}/"' in html


def _programme(*sessions: Session) -> Schedule:
    return Schedule(sessions=sessions, rooms=("MAIN HALL",), source="schedule")


class TestSpeakerProfiles:
    def test_the_slug_is_the_name(self):
        ada = Speaker(name="Ada Lovelace", code="ADA001")
        zoe = Speaker(name="Zoë Müller-Ørsted", code="ZOE001")
        schedule = _programme(Session(code="AAA111", title="T", speakers=(zoe, ada)))
        assert [profile.slug for profile in schedule.profiles] == ["ada-lovelace", "zoe-muller-rsted"]
        assert schedule.slug_of(ada) == "ada-lovelace"
        assert schedule.profile("ada-lovelace").speaker == ada
        assert schedule.profile("nobody") is None

    def test_two_people_with_one_name_get_a_page_each(self):
        first = Speaker(name="Sam Smith", code="AAA001")
        second = Speaker(name="Sam Smith", code="BBB002")
        schedule = _programme(
            Session(code="AAA111", title="One", speakers=(first,)),
            Session(code="BBB222", title="Two", speakers=(second,)),
        )
        assert [profile.slug for profile in schedule.profiles] == ["sam-smith", "sam-smith-bbb002"]
        assert [s.title for s in schedule.profile("sam-smith-bbb002").sessions] == ["Two"]

    def test_a_name_with_nothing_for_a_slug_uses_the_code(self):
        speaker = Speaker(name="山田太郎", code="YAM001")
        schedule = _programme(Session(code="AAA111", title="T", speakers=(speaker,)))
        assert schedule.slug_of(speaker) == "yam001"

    def test_someone_not_in_the_programme_has_no_page(self):
        assert _programme().slug_of(Speaker(name="Nobody")) == ""

    def test_sessions_are_in_running_order(self):
        ada = Speaker(name="Ada Lovelace", code="ADA001")
        at = lambda hour: dt.datetime(2027, 2, 17, hour, tzinfo=dt.UTC)  # noqa: E731
        schedule = _programme(
            Session(code="CCC333", title="Unscheduled", speakers=(ada,)),
            Session(code="BBB222", title="Afternoon", speakers=(ada,), start=at(14), end=at(15)),
            Session(code="AAA111", title="Morning", speakers=(ada,), start=at(9), end=at(10)),
        )
        assert [s.title for s in schedule.profiles[0].sessions] == ["Morning", "Afternoon", "Unscheduled"]


class TestSpeakerPage:
    def test_every_speaker_has_a_page(self, client: Client):
        for profile in get_schedule().profiles:
            response = client.get(f"/talks/speakers/{profile.slug}/")
            assert response.status_code == HTTPStatus.OK, profile.slug
            html = response.content.decode()
            title = " ".join(re.search(r"<title>(.*?)</title>", html, re.S).group(1).split())
            assert unescape(title) == f"{profile.speaker.name} - {get_event().name}"
            for session in profile.sessions:
                assert f'href="/talks/{session.code}/"' in html

    def test_says_who_they_are_and_what_they_give(self, client: Client, released):
        profile = get_schedule().profiles[0]
        html = client.get(f"/talks/speakers/{profile.slug}/").content.decode()
        assert f'<h1 class="talk-title">{profile.speaker.name}</h1>' in html
        assert profile.sessions[0].title in html
        assert profile.sessions[0].start.strftime("%A") in html
        assert 'href="/talks/speakers/">← Speakers</a>' in html

    def test_unfurls_with_the_card_of_their_first_session(self, client: Client):
        profile = get_schedule().profiles[0]
        html = client.get(f"/talks/speakers/{profile.slug}/").content.decode()
        assert f"/static/images/og/talks/{profile.sessions[0].code}.png" in html
        assert f'<link rel="canonical" href="https://2027.djangocon.eu/talks/speakers/{profile.slug}/" />' in html
        assert profile.speaker.name in re.search(r'<meta name="description"\s+content="([^"]*)"', html).group(1)

    def test_an_unknown_speaker_is_not_found(self, client: Client):
        assert client.get("/talks/speakers/nobody-at-all/").status_code == HTTPStatus.NOT_FOUND

    def test_talk_pages_link_their_speakers_to_it(self, client: Client):
        schedule = get_schedule()
        session = schedule.sessions[0]
        html = client.get(f"/talks/{session.code}/").content.decode()
        assert f'href="/talks/speakers/{schedule.slug_of(session.speakers[0])}/"' in html

    def test_is_in_the_sitemap(self, client: Client):
        sitemap = client.get("/sitemap.xml").content.decode()
        for profile in get_schedule().profiles:
            assert f"/talks/speakers/{profile.slug}/</loc>" in sitemap

    def test_a_bio_written_in_markdown_is_rendered(self, client: Client, tmp_path, settings):
        data = _exported()
        person = data["sessions"][0]["speakers"][0]
        person["biography"] = "I maintain [a thing](https://example.org) and **more**. <script>no</script>"
        _content_with_schedule(tmp_path, settings, data)
        slug = get_schedule().slug_of(Speaker(name=person["name"], code=person["code"]))
        for path in (f"/talks/speakers/{slug}/", "/talks/speakers/", f"/talks/{data['sessions'][0]['code']}/"):
            html = client.get(path).content.decode()
            assert '<a href="https://example.org" rel="nofollow noopener">a thing</a>' in html, path
            assert "<strong>more</strong>" in html, path
            assert "<script>no</script>" not in html, path


class TestTypeFilter:
    def test_one_button_per_session_type(self, client: Client):
        html = client.get("/talks/schedule/").content.decode()
        types = get_schedule().types
        assert len(types) > 1
        for session_type in types:
            assert f'data-filter-type="{slugify(session_type)}"' in html

    def test_cards_carry_the_class_the_filter_matches(self, client: Client):
        html = client.get("/talks/schedule/").content.decode()
        for session_type in get_schedule().types:
            assert f"session-card--{slugify(session_type)}" in html
