"""/llms.txt: the site summarised for language models (https://llmstxt.org/)."""

import re
from http import HTTPStatus

from django.test import Client

from djangocon.site.utils.content import get_navigation


def _body(client: Client) -> str:
    return client.get("/llms.txt").content.decode()


def test_served_as_plain_text(client: Client):
    response = client.get("/llms.txt")
    assert response.status_code == HTTPStatus.OK
    assert response["Content-Type"].startswith("text/plain")


def test_follows_the_llms_txt_shape(client: Client):
    """An H1 with the name first, then a blockquote summary, then H2 sections of links."""
    lines = _body(client).splitlines()
    assert lines[0] == "# DjangoCon Europe 2027"
    assert lines[2].startswith("> The official Django conference in Europe")
    assert "## Information" in lines
    assert "## Optional" in lines


def test_states_the_dates_and_venue(client: Client):
    body = _body(client)
    en_dash = chr(0x2013)
    assert f"- Dates: 17{en_dash}21 February 2027" in body
    assert "SoWi University Innsbruck" in body


def test_lists_every_menu_page_with_an_absolute_link(client: Client):
    body = _body(client)
    for item in get_navigation()["site_menu"].values():
        for label, href in item.get("submenu", {}).items():
            assert f"- [{label}](http://testserver{href})" in body


def test_links_carry_the_page_description(client: Client):
    assert re.search(r"- \[Grants\]\(http://testserver/information/grants/\): Opportunity grants cover", _body(client))


def test_text_is_not_html_escaped(client: Client):
    body = _body(client)
    assert "&amp;" not in body
    assert "&#x27;" not in body
