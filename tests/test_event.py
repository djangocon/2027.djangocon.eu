"""content/event.json: the edition's facts, read by the pages instead of being written into them."""

import datetime as dt
import json
import re
import shutil

import pytest
from django.test import Client

from djangocon.site.utils.content import content_dir
from djangocon.site.utils.event import EVENT_FILE
from djangocon.site.utils.event import get_event


@pytest.fixture
def next_edition(tmp_path, settings):
    """A copy of the content tree with another edition's facts in event.json."""
    root = tmp_path / "content"
    shutil.copytree(content_dir(), root)
    data = json.loads((root / EVENT_FILE).read_text(encoding="utf-8"))
    data.update(
        name="DjangoCon Europe 2028",
        site="https://2028.djangocon.eu/",
        start="2028-02-28",
        end="2028-03-03",
        sprints_start="2028-03-02",
        tickets_url="https://tickets.example/djceu28/",
        tickets=[{"name": "Everyone", "price": 42, "description": "One price."}],
    )
    data["venue"].update(name="Some Hall", street="Main Street 1", city="Elsewhere")
    (root / EVENT_FILE).write_text(json.dumps(data), encoding="utf-8")
    settings.CONTENT_DIR = root


class TestEvent:
    def test_dates_within_one_month(self):
        event = get_event()
        en_dash = chr(0x2013)
        assert event.dates == f"17{en_dash}21 February 2027"
        assert event.dates_ascii == "17-21 February 2027"
        assert event.days_ascii == "17-21 February"

    @pytest.mark.usefixtures("next_edition")
    def test_dates_across_two_months(self):
        assert get_event().dates_ascii == "28 February - 3 March 2028"

    def test_site_and_domain(self):
        event = get_event()
        assert event.site == "https://2027.djangocon.eu"
        assert event.domain == "2027.djangocon.eu"

    def test_doors_open_in_innsbruck_time(self):
        doors = get_event().doors_open_at
        assert doors.isoformat() == "2027-02-17T08:30:00+01:00"

    def test_sprints_are_within_the_event(self):
        event = get_event()
        assert event.start < event.sprints_start <= event.end

    def test_venue_address_on_one_line(self):
        assert get_event().venue.address == (
            "SoWi University Innsbruck, Universitätsstrasse 15, 6020 Innsbruck, Austria"
        )


@pytest.mark.usefixtures("next_edition")
class TestPagesFollowTheFile:
    """Change event.json and nothing is left saying last year's name, address or venue."""

    def test_head_tags(self, client: Client):
        html = client.get("/information/venue/").content.decode()
        assert '<link rel="canonical" href="https://2028.djangocon.eu/information/venue/" />' in html
        assert '<meta property="og:site_name" content="DjangoCon Europe 2028" />' in html
        assert "2027.djangocon.eu" not in re.search(r"<head>.*?</head>", html, re.S).group(0)

    def test_home_title_and_description(self, client: Client):
        html = client.get("/").content.decode()
        title = " ".join(re.search(r"<title>(.*?)</title>", html, re.S).group(1).split())
        assert title == "DjangoCon Europe 2028 - Elsewhere, 28 February - 3 March"
        assert "Elsewhere, Austria, 28 February - 3 March 2028." in html

    def test_ticket_cards_and_links(self, client: Client):
        html = client.get("/").content.decode()
        assert re.findall(r'<div class="price">(\d+)€</div>', html) == ["42"]
        assert '<a class="ticket-cta" href="https://tickets.example/djceu28/">Get your ticket now</a>' in html
        assert '<a href="https://tickets.example/djceu28/" class="hero-btn">Grab your ticket now</a>' in html
        assert re.search(
            r'<a href="https://tickets\.example/djceu28/"\s+class="hero-btn"\s+id="navbar-hero-btn">', html
        )

    def test_structured_data(self, client: Client):
        html = client.get("/").content.decode()
        (block,) = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        event = next(node for node in json.loads(block)["@graph"] if node["@type"] == "Event")
        assert event["name"] == "DjangoCon Europe 2028"
        assert (event["startDate"], event["endDate"]) == ("2028-02-28", "2028-03-03")
        assert event["location"][0]["name"] == "Some Hall"
        assert event["offers"] == {
            "@type": "AggregateOffer",
            "url": "https://tickets.example/djceu28/",
            "lowPrice": "42",
            "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock",
        }

    def test_llms_txt(self, client: Client):
        body = client.get("/llms.txt").content.decode()
        assert body.startswith("# DjangoCon Europe 2028\n")
        assert "- Venue: Some Hall, Main Street 1, 6020 Elsewhere, Austria" in body
        assert "- Tickets: https://tickets.example/djceu28/" in body

    def test_conference_week_follows_the_dates(self, client: Client, settings):
        settings.DEBUG = True
        html = client.get("/?now=2028-03-02T10:00").content.decode()
        assert 'data-phase="during"' in html
        assert "Day 4 of 5 · Sprints" in html
        assert "Some Hall, Main Street 1." in html

    def test_countdown_runs_to_the_doors_opening(self, client: Client, settings):
        settings.DEBUG = True
        html = client.get("/?now=2028-02-01T10:00").content.decode()
        assert 'data-countdown="2028-02-28T08:30:00+01:00"' in html
        assert dt.date(2028, 2, 28) == get_event().start
