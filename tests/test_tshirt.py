"""The 3D shirt on the T-shirt page: hidden until a design is in the repository."""

import re
import shutil

import pytest
from django.contrib.staticfiles import finders
from django.test import Client

from djangocon.site.utils import tshirt

PAGE = "/information/tshirts/"


@pytest.fixture
def designs(tmp_path, monkeypatch):
    """An empty stand-in for static/images/tshirt/, whatever the repository holds by now."""
    monkeypatch.setattr(tshirt, "DESIGNS", tmp_path)
    return tmp_path


def _html(client: Client, query: str = "") -> str:
    return client.get(PAGE + query).content.decode()


@pytest.mark.usefixtures("designs")
def test_without_a_design_the_page_is_only_its_text(client: Client):
    html = _html(client)
    assert "data-tshirt" not in html
    assert "tshirt.min.js" not in html
    assert "100% organic" in html
    assert html.count(">T-Shirts</h2>") == 1


def test_adding_a_front_print_brings_the_viewer(client: Client, designs):
    (designs / "front.png").touch()
    html = _html(client)
    assert 'data-front="/static/images/tshirt/front.png"' in html
    assert "data-back" not in html
    assert "tshirt.min.js" in html
    assert "Sample design" not in html
    assert "100% organic" in html


def test_a_back_print_is_optional(client: Client, designs):
    (designs / "front.svg").touch()
    (designs / "back.webp").touch()
    assert 'data-back="/static/images/tshirt/back.webp"' in _html(client)


def test_a_back_print_alone_is_not_a_design(client: Client, designs):
    (designs / "back.svg").touch()
    assert "data-tshirt" not in _html(client)


def test_the_sample_shows_only_in_development(client: Client, settings):
    settings.DEBUG = True
    html = _html(client, "?sample")
    assert "Sample design" in html
    for url in re.findall(r'data-(?:front|back)="/static/([^"]+)"', html):
        assert finders.find(url), url
    settings.DEBUG = False
    assert "Sample design" not in _html(client, "?sample")


def test_the_sample_is_never_taken_for_the_design(client: Client, designs):
    shutil.copytree(tshirt.settings.APPS_DIR / "static/images/tshirt/sample", designs / "sample")
    assert "data-tshirt" not in _html(client)


def test_without_webgl_the_prints_are_plain_images(client: Client, designs):
    (designs / "front.svg").touch()
    flat = _html(client).split('class="tshirt-flat"', 1)[1].split("</div>", 1)[0]
    assert 'src="/static/images/tshirt/front.svg"' in flat
    assert 'alt="The print on the front of the T-shirt"' in flat
