"""The signage screen for a TV at the venue (/screen/, see utils/screen.py and screen.js).

What is on now and next is worked out in the browser from the clock, so these
tests cover what the server sends: the rows the script draws from, the slides
beside them, the QR codes, and a page that is the same from one request to
the next (the script reloads the screen when it is not).
"""

import json
import re
import shutil
from html import unescape
from http import HTTPStatus
from pathlib import Path

import pytest
import segno
from django.test import Client

from djangocon.site.utils import qr
from djangocon.site.utils.content import content_dir
from djangocon.site.utils.content import get_sponsors
from djangocon.site.utils.schedule import EXTRAS_FILE
from djangocon.site.utils.screen import sponsor_slides

SIGN_UP = "https://forms.example/lightning?day=1&slot=2"

SCHEDULE = {
    "source": "schedule",
    "rooms": ["Main hall", "Workshops"],
    "sessions": [
        {
            "code": "KEY001",
            "title": "Opening <keynote>",
            "type": "Keynote",
            "room": "Main hall",
            "start": "2027-02-17T09:30:00+01:00",
            "end": "2027-02-17T10:25:00+01:00",
            "speakers": [{"name": "Ada Lovelace"}, {"name": "Grace Hopper"}],
        },
        {
            "code": "WRK001",
            "title": "A workshop",
            "type": "Workshop",
            "room": "Workshops",
            "start": "2027-02-17T11:30:00+01:00",
            "end": "2027-02-17T12:20:00+01:00",
            "speakers": [{"name": "Mary Jackson"}],
        },
    ],
    "extras": [
        {"title": "Coffee", "start": "2027-02-17T11:00:00+01:00", "end": "2027-02-17T11:30:00+01:00", "kind": "break"},
        {
            "title": "Lightning Talks",
            "start": "2027-02-17T16:45:00+01:00",
            "end": "2027-02-17T17:30:00+01:00",
            "kind": "event",
        },
    ],
}

SPRINTS = {"title": "Sprints", "start": "2027-02-20T09:00", "end": "2027-02-20T18:00", "where": "Room 3"}


def _content(tmp_path, settings, sign_up: str = "") -> Path:
    root = tmp_path / "content"
    shutil.copytree(content_dir(), root)
    (root / "schedule.json").write_text(json.dumps(SCHEDULE), encoding="utf-8")
    (root / EXTRAS_FILE).write_text(json.dumps({"extras": [SPRINTS]}), encoding="utf-8")
    companion = root / "home" / "companion.md"
    text = companion.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^lightning_signup:.*$", f"lightning_signup: {sign_up}", text, count=1)
    companion.write_text(text, encoding="utf-8")
    settings.CONTENT_DIR = root
    return root


@pytest.fixture
def venue(tmp_path, settings):
    """A small published timetable, and no lightning talk sign-up link yet."""
    return _content(tmp_path, settings)


@pytest.fixture
def with_sign_up(tmp_path, settings):
    """The same timetable, with the lightning talk sign-up link filled in."""
    return _content(tmp_path, settings, sign_up=SIGN_UP)


def _rows(html: str) -> list[dict]:
    match = re.search(r'<script id="screen-rows" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(match.group(1))


def _rooms(html: str) -> list[str]:
    match = re.search(r'<script id="screen-rooms" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(match.group(1))


class TestQrCode:
    def test_draws_every_dark_module_inside_a_quiet_zone(self):
        matrix = segno.make(SIGN_UP, error="m", micro=False).matrix
        svg = qr.svg(SIGN_UP, "Sign up")
        size = len(matrix) + 2 * qr.QUIET_ZONE
        assert f'viewBox="0 0 {size} {size}"' in svg
        runs = re.findall(r"M(\d+) (\d+)h(\d+)v1h-\d+z", svg)
        assert sum(int(length) for _, _, length in runs) == sum(map(sum, matrix))
        for x, y, length in runs:
            row = matrix[int(y) - qr.QUIET_ZONE]
            start = int(x) - qr.QUIET_ZONE
            assert all(row[start : start + int(length)])

    def test_is_a_labelled_image_with_no_inline_style(self):
        svg = qr.svg("https://example.com/", 'A "quoted" <label>')
        assert 'role="img"' in svg
        assert 'aria-label="A &quot;quoted&quot; &lt;label&gt;"' in svg
        assert "style=" not in svg


class TestScreen:
    def test_is_a_page_of_its_own_that_asks_not_to_be_indexed(self, client: Client, venue):
        response = client.get("/screen/")
        html = response.content.decode()
        assert response.status_code == HTTPStatus.OK
        assert response["X-Robots-Tag"] == "noindex"
        assert '<meta name="robots" content="noindex" />' in html
        assert "css/screen.min.css" in html
        assert "js/screen.min.js" in html
        assert "skip-link" not in html
        assert "custom-footer" not in html
        assert "style=" not in html

    def test_sends_the_sessions_and_extras_in_running_order(self, client: Client, venue):
        rows = _rows(client.get("/screen/").content.decode())
        assert [row["title"] for row in rows] == [
            "Opening <keynote>",
            "Coffee",
            "A workshop",
            "Lightning Talks",
            "Sprints",
        ]
        keynote, coffee, _, lightning, sprints = rows
        assert keynote == {
            "kind": "session",
            "title": "Opening <keynote>",
            "type": "Keynote",
            "room": "Main hall",
            "speakers": "Ada Lovelace & Grace Hopper",
            "start": "2027-02-17T09:30:00+01:00",
            "end": "2027-02-17T10:25:00+01:00",
        }
        assert (coffee["kind"], coffee["lightning"]) == ("break", False)
        assert (lightning["kind"], lightning["lightning"]) == ("event", True)
        assert (sprints["where"], sprints["start"]) == ("Room 3", "2027-02-20T09:00:00+01:00")

    def test_sends_the_rooms_in_order_and_the_event_dates_for_the_script(self, client: Client, venue):
        html = client.get("/screen/").content.decode()
        assert _rooms(html) == SCHEDULE["rooms"]
        assert 'data-time-zone="Europe/Vienna"' in html
        assert 'data-start="2027-02-17"' in html
        assert 'data-end="2027-02-21"' in html
        assert 'data-sprints-start="2027-02-20"' in html
        assert "screen--one-room" not in html

    def test_one_room_for_a_screen_at_its_door(self, client: Client, venue):
        html = client.get("/screen/?room=WORKSHOPS").content.decode()
        assert _rooms(html) == ["Workshops"]
        assert "screen--one-room" in html
        assert [row["title"] for row in _rows(html) if row["kind"] == "session"] == ["A workshop"]
        assert "Coffee" in [row["title"] for row in _rows(html)]
        main_hall = _rows(client.get("/screen/?room=main-hall").content.decode())
        assert [row["title"] for row in main_hall if row["kind"] == "session"] == ["Opening <keynote>"]

    def test_an_unknown_room_is_not_found(self, client: Client, venue):
        assert client.get("/screen/?room=cellar").status_code == HTTPStatus.NOT_FOUND

    def test_is_the_same_from_one_request_to_the_next(self, client: Client, venue):
        """screen.js fetches the page every minute and takes any difference as a change to show."""
        assert client.get("/screen/").content == client.get("/screen/").content

    def test_follows_the_previewed_moment(self, client: Client, venue, settings):
        settings.DEBUG = True
        html = client.get("/screen/?now=2027-02-17T11:10").content.decode()
        assert 'data-now="2027-02-17T11:10:00+01:00"' in html

    def test_shows_the_schedule_as_a_qr_code(self, client: Client, venue):
        html = client.get("/screen/").content.decode()
        assert 'data-screen-slide="schedule"' in html
        assert qr.svg("https://2027.djangocon.eu/talks/schedule/", "QR code to the schedule") in html

    def test_thanks_the_sponsors(self, client: Client, venue):
        html = client.get("/screen/").content.decode()
        assert 'alt="Django Software Foundation"' in html
        count = sum(len(entries) for entries in get_sponsors().values())
        assert html.count('data-screen-slide="sponsor"') == html.count('class="screen-sponsor-logo"') == count > 0

    def test_shows_the_venue_facts_the_app_shows_on_a_slide_of_their_own(self, client: Client, venue):
        html = client.get("/screen/").content.decode()
        facts = html[html.index('data-screen-slide="facts"') :]
        facts = facts[: facts.index("</section>")]
        assert "conduct@djangocon.eu" in facts
        assert "Emergency" in facts

    def test_is_not_in_the_sitemap(self, client: Client, venue):
        assert "/screen/" not in client.get("/sitemap.xml").content.decode()


class TestLightningTalkSignUp:
    def test_no_slide_until_there_is_a_link(self, client: Client, venue):
        assert 'data-screen-slide="lightning"' not in client.get("/screen/").content.decode()

    def test_the_link_becomes_a_qr_code(self, client: Client, with_sign_up):
        html = client.get("/screen/").content.decode()
        assert 'data-screen-slide="lightning"' in html
        assert qr.svg(SIGN_UP, "QR code to sign up for a lightning talk") in html
        assert html.index('data-screen-slide="lightning"') < html.index('data-screen-slide="schedule"')


def _choices(page: str) -> dict[str, tuple[str, bool]]:
    """The links in the options menu: label -> (address, whether it is the current choice)."""
    menu = page[page.index('class="screen-options"') :]
    links = re.findall(r'<a href="([^"]*)"\s*(aria-current="true")?\s*>([^<]*)</a>', menu)
    return {label.strip(): (unescape(url), bool(current)) for url, current, label in links}


class TestDisplayOptions:
    def test_dark_with_every_room_unless_asked_otherwise(self, client: Client, venue):
        page = client.get("/screen/").content.decode()
        assert 'data-theme="dark"' in page
        assert '<meta name="color-scheme" content="dark" />' in page
        assert "logo_djceu27.svg" in page
        assert _choices(page) == {
            "Dark": ("/screen/", True),
            "Light": ("/screen/?theme=light", False),
            "All rooms": ("/screen/", True),
            "Main hall": ("/screen/?room=main-hall", False),
            "Workshops": ("/screen/?room=workshops", False),
        }

    def test_light_for_a_bright_room(self, client: Client, venue):
        page = client.get("/screen/?theme=light").content.decode()
        assert 'data-theme="light"' in page
        assert '<meta name="color-scheme" content="light" />' in page
        assert "logo_djceu27_light.svg" in page
        assert _choices(page)["Light"] == ("/screen/?theme=light", True)
        assert _choices(page)["Dark"] == ("/screen/", False)

    def test_a_theme_it_does_not_have_is_the_dark_one(self, client: Client, venue):
        page = client.get("/screen/?theme=neon").content.decode()
        assert 'data-theme="dark"' in page
        assert _choices(page)["Dark"][1]

    def test_a_choice_keeps_the_other_flags(self, client: Client, venue):
        choices = _choices(client.get("/screen/?theme=light&room=Workshops").content.decode())
        assert choices["Dark"] == ("/screen/?room=Workshops", False)
        assert choices["All rooms"] == ("/screen/?theme=light", False)
        assert choices["Main hall"] == ("/screen/?theme=light&room=main-hall", False)
        assert choices["Workshops"] == ("/screen/?theme=light&room=workshops", True)

    def test_names_the_flags(self, client: Client, venue):
        page = client.get("/screen/").content.decode()
        assert "<code>?theme=</code>" in page
        assert "<code>?room=</code>" in page
        assert "<code>?now=</code>" not in page

    def test_offers_moments_to_preview_while_developing(self, client: Client, venue, settings):
        settings.DEBUG = True
        choices = _choices(client.get("/screen/?theme=light&now=2027-02-18T11:10").content.decode())
        assert choices["Day 2 · 11:10"] == ("/screen/?theme=light&now=2027-02-18T11%3A10", True)
        assert choices["Sprints"] == ("/screen/?theme=light&now=2027-02-20T10%3A00", False)
        assert choices["Real time"] == ("/screen/?theme=light", False)
        assert choices["Dark"] == ("/screen/?now=2027-02-18T11%3A10", False)


class TestSponsorSlides:
    def test_one_slide_per_sponsor_in_tier_order(self):
        sponsors = {
            "Gold": [{"name": "a"}],
            "Silver": [{"name": "b"}, {"name": "c"}],
            "Venue": [{"name": "d"}],
        }
        slides = sponsor_slides(sponsors)
        assert [(slide["tier"], slide["name"]) for slide in slides] == [
            ("Gold", "a"),
            ("Silver", "b"),
            ("Silver", "c"),
            ("Venue", "d"),
        ]

    def test_shows_a_short_address(self):
        slides = sponsor_slides(
            {
                "Gold": [
                    {"name": "a", "url": "https://www.example.com/cloud/"},
                    {"name": "b", "url": "http://example.org"},
                    {"name": "c"},
                ]
            }
        )
        assert [slide["domain"] for slide in slides] == ["example.com/cloud", "example.org", ""]

    def test_no_sponsors_no_slides(self):
        assert sponsor_slides({}) == []
