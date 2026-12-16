"""The installed app's companion layout during conference week (see _companion.scss).

Whether the site runs as an installed app is only known in the browser
(display-mode: standalone), so these tests cover what the server decides:
the phase marker, and the companion markup that is sent in conference week
and only then.
"""

import datetime as dt
from http import HTTPStatus

import pytest
from django.test import Client
from django.utils import timezone

from djangocon.site.utils.schedule import event_day

DURING = "2027-02-18T11:00"
BEFORE = "2026-12-08T12:00"


@pytest.fixture
def at(client: Client, settings):
    """GET a page as it renders at a given moment (the DEBUG-only ?now= preview)."""
    settings.DEBUG = True

    def get(path: str, moment: str, extra: str = "") -> str:
        separator = "&" if "?" in path else "?"
        return client.get(f"{path}{separator}now={moment}{extra}").content.decode()

    return get


class TestConferenceWeek:
    def test_home_carries_the_now_screen_and_tab_bar(self, at):
        html = at("/", DURING)
        assert 'data-phase="during"' in html
        assert 'class="companion companion-only"' in html
        assert 'class="companion-tabbar"' in html
        assert "Day 2 of 5 · Conference" in html
        assert 'id="need-to-know"' in html

    def test_the_tab_bar_is_on_every_page(self, at):
        assert 'class="companion-tabbar"' in at("/information/venue/", DURING)

    def test_marketing_sections_can_be_hidden(self, at):
        html = at("/", DURING)
        # Everything from the hero to past editions is wrapped; sponsors stay.
        assert html.index('class="companion-hide"') < html.index("hero-section")

    def test_sprint_days_say_so(self, at):
        html = at("/", "2027-02-20T10:00")
        assert "Day 4 of 5 · Sprints" in html
        assert "Sprints today" in html


class TestOutsideConferenceWeek:
    @pytest.mark.parametrize("moment", [BEFORE, "2027-03-01T10:00"])
    def test_no_companion_markup(self, at, moment):
        html = at("/", moment)
        assert "companion-tabbar" not in html
        assert 'class="companion companion-only"' not in html


class TestTabBar:
    def test_schedule_tab(self, at):
        html = at("/talks/schedule/", DURING)
        assert _current_tab(html) == "Schedule"

    def test_my_schedule_tab(self, at):
        html = at("/talks/schedule/?mine", DURING)
        assert _current_tab(html) == "My schedule"


def _current_tab(html: str) -> str:
    tabbar = html[html.index('class="companion-tabbar"') :]
    current = tabbar[: tabbar.index('aria-current="page"')]
    after = tabbar[tabbar.index('aria-current="page"') :]
    assert current  # a tab is marked
    return after.split("<span>")[1].split("</span>")[0]


class TestNeedToKnow:
    def test_wifi_falls_back_to_the_registration_desk(self, at):
        assert "Ask at the registration desk." in at("/", DURING)

    def test_emergency_number_is_tappable(self, at):
        assert 'href="tel:112"' in at("/", DURING)

    def test_coc_email_from_the_content_file(self, at):
        assert 'href="mailto:conduct@djangocon.eu"' in at("/", DURING)


class TestStandalonePreview:
    def test_offered_only_with_debug(self, client: Client, settings):
        settings.DEBUG = True
        assert "data-preview-tools" in client.get("/").content.decode()
        settings.DEBUG = False
        assert "data-preview-tools" not in client.get("/").content.decode()


class TestDebugBar:
    """The preview bar: DEBUG only, and its cookie must never move production's clock."""

    def test_shown_only_with_debug(self, client: Client, settings):
        settings.DEBUG = True
        assert "data-debug-bar" in client.get("/").content.decode()
        settings.DEBUG = False
        assert "data-debug-bar" not in client.get("/").content.decode()

    def test_cookie_sets_the_moment_on_every_page(self, client: Client, settings):
        settings.DEBUG = True
        client.cookies["preview_now"] = DURING
        assert 'data-phase="during"' in client.get("/").content.decode()
        assert 'data-phase="during"' in client.get("/talks/schedule/").content.decode()

    def test_now_in_the_url_beats_the_cookie(self, client: Client, settings):
        settings.DEBUG = True
        client.cookies["preview_now"] = DURING
        assert 'data-phase="before"' in client.get(f"/?now={BEFORE}").content.decode()

    def test_cookie_is_ignored_in_production(self, client: Client, settings, monkeypatch):
        """A preview_now cookie that reaches a DEBUG-off server changes nothing."""
        settings.DEBUG = False
        monkeypatch.setattr("django.utils.timezone.now", lambda: dt.datetime(2026, 12, 8, 11, 0, tzinfo=dt.UTC))
        client.cookies["preview_now"] = DURING
        html = client.get("/").content.decode()
        assert 'data-phase="before"' in html
        assert "data-now" not in html
        assert "data-debug-bar" not in html

    def test_a_bad_cookie_falls_back_to_real_time(self, client: Client, settings):
        settings.DEBUG = True
        client.cookies["preview_now"] = "not-a-date"
        response = client.get("/")
        assert response.status_code == HTTPStatus.OK
        assert "data-now" not in response.content.decode()


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (dt.date(2027, 2, 16), None),
        (dt.date(2027, 2, 17), (1, "Conference")),
        (dt.date(2027, 2, 19), (3, "Conference")),
        (dt.date(2027, 2, 20), (4, "Sprints")),
        (dt.date(2027, 2, 21), (5, "Sprints")),
        (dt.date(2027, 2, 22), None),
    ],
)
def test_event_day(day, expected):
    moment = timezone.make_aware(dt.datetime.combine(day, dt.time(12)))
    result = event_day(moment)
    assert (result and (result["number"], result["kind"])) == expected
