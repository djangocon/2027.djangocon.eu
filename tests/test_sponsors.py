"""The sponsors page: a content page like any other, whose layout lists the sponsors."""

import re
from http import HTTPStatus

from django.test import Client
from django.urls import resolve

from djangocon.site import views
from djangocon.site.utils.content import get_sponsors
from djangocon.site.utils.event import get_event


def test_is_served_by_the_view_every_content_page_uses():
    assert resolve("/sponsors/sponsors/").func is views.page


def test_lists_every_sponsor_under_its_tier(client: Client):
    response = client.get("/sponsors/sponsors/")
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode()
    sponsors = get_sponsors()
    assert sponsors
    for tier, entries in sponsors.items():
        assert f'<p class="sponsors-categories">{tier}</p>' in html
        for sponsor in entries:
            assert f'alt="{sponsor["name"]}"' in html


def test_is_named_as_in_the_menu(client: Client):
    html = client.get("/sponsors/sponsors/").content.decode()
    title = " ".join(re.search(r"<title>(.*?)</title>", html, re.S).group(1).split())
    assert title == f"Sponsors - {get_event().name}"


def test_is_in_llms_txt(client: Client):
    assert "/sponsors/sponsors/)" in client.get("/llms.txt").content.decode()


def test_description_ends_with_its_link(client: Client):
    html = client.get("/sponsors/sponsors/").content.decode()
    for entries in get_sponsors().values():
        for sponsor in entries:
            if link := sponsor.get("description_link"):
                assert f'href="{link["url"]}"' in html
                assert link["text"] in html
