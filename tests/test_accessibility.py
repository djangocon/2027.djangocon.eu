"""Keyboard access: the way past the header."""

import re
from pathlib import Path

import pytest
from django.test import Client

PAGES = ["/", "/talks/schedule/", "/information/venue/", "/no-such-page/"]


@pytest.mark.parametrize("path", PAGES)
def test_skip_link_is_the_first_thing_in_the_page(client: Client, path):
    """Without it a keyboard user tabs through the logo, five menus and the header buttons on every page."""
    body = client.get(path).content.decode().split("<body>", 1)[1]
    assert body.lstrip().startswith('<a class="skip-link" href="#main">Skip to content</a>')


@pytest.mark.parametrize("path", PAGES)
def test_skip_link_lands_on_the_one_main_landmark(client: Client, path):
    html = client.get(path).content.decode()
    assert len(re.findall(r"<main\b", html)) == 1
    assert '<main class="innerBody" id="main" tabindex="-1">' in html
    assert html.index('class="container-fluid header') < html.index("<main")


def test_skip_link_shows_when_it_has_focus():
    """It sits off-screen until then; a link that never shows is no use to a sighted keyboard user."""
    css = Path("djangocon/static/css/project.css").read_text(encoding="utf-8")
    assert ".skip-link:focus" in css
