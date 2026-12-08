"""The home page's important dates tick themselves once their day comes."""

import datetime as dt
import re

import pytest
from django.test import Client

from djangocon.site.templatetags.markdown_extras import mark_past_dates

ITEM = '<div class="date-item" data-date="2026-11-15"><span class="date">15th</span> CfP deadline</div>'


@pytest.mark.parametrize(
    ("today", "done"),
    [
        (dt.date(2026, 11, 14), False),  # the day before
        (dt.date(2026, 11, 15), True),  # on the day
        (dt.date(2026, 12, 1), True),  # after
    ],
)
def test_a_date_gets_a_check_from_its_day_on(today, done):
    html = mark_past_dates(ITEM, today)
    assert ("✓" in html) is done
    assert ("is-past" in html) is done


def test_an_upcoming_date_is_left_untouched():
    assert mark_past_dates(ITEM, dt.date(2026, 1, 1)) == ITEM


def test_a_date_already_marked_past_is_not_marked_twice():
    item = ITEM.replace('class="date-item"', 'class="date-item is-past"')
    html = mark_past_dates(item, dt.date(2026, 12, 1))
    assert html.count("is-past") == 1
    assert html.count("✓") == 1


def test_markup_without_a_date_is_left_alone():
    html = '<div class="date-item"><span class="date">TBA</span> Something</div>'
    assert mark_past_dates(html, dt.date(2030, 1, 1)) == html


def _ticked_labels(body):
    items = re.findall(r'<div class="date-item[^"]*" data-date="[^"]+">(.*?)</div>', body, re.DOTALL)
    return [re.sub(r"<[^>]+>", "", item).strip() for item in items if "date-check" in item]


def test_home_page_ticks_the_dates_that_have_come(client: Client, monkeypatch):
    monkeypatch.setattr("django.utils.timezone.localdate", lambda *args, **kwargs: dt.date(2026, 12, 8))
    ticked = _ticked_labels(client.get("/").content.decode())
    assert "15th Call for Participation deadline ✓(done)" in ticked
    assert any("First featured talks announced" in label for label in ticked)
    assert not any("First schedule release" in label for label in ticked)
    assert not any("Main conference" in label for label in ticked)


def test_home_page_has_no_hand_written_closed_pill(client: Client):
    assert "date-status" not in client.get("/").content.decode()
