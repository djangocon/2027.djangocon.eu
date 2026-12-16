"""The Content-Security-Policy header, and the markup it relies on."""

import re
from http import HTTPStatus

import pytest
from django.test import Client

from djangocon.site.security_headers import POLICY
from djangocon.site.sitemaps import ContentSitemap


def _policy(response) -> dict[str, list[str]]:
    header = response.get("Content-Security-Policy") or response["Content-Security-Policy-Report-Only"]
    directives = (part.split() for part in header.split(";"))
    return {name: sources for name, *sources in directives}


def test_enforced_in_production(client: Client, settings):
    settings.DEBUG = False
    response = client.get("/")
    assert "Content-Security-Policy" in response
    assert "Content-Security-Policy-Report-Only" not in response


@pytest.mark.parametrize("directive", ["script-src", "style-src"])
def test_nothing_inline_is_allowed(client: Client, directive):
    sources = _policy(client.get("/"))[directive]
    assert "'unsafe-inline'" not in sources
    assert "'unsafe-eval'" not in sources


def test_every_page_has_it(client: Client):
    for path in ContentSitemap().items():
        assert _policy(client.get(path)) == {name: list(sources) for name, sources in POLICY.items()}, path


def test_no_inline_styles_or_handlers(client: Client):
    """style-src 'self' blocks style attributes and <style>; script-src blocks onclick=."""
    for path in ContentSitemap().items():
        html = client.get(path).content.decode()
        assert not re.search(r"<style\b", html), path
        assert not re.search(r"\sstyle=", html), path
        assert not re.search(r"\son[a-z]+=", html), path


def test_every_iframe_host_is_allowed(client: Client):
    frames = POLICY["frame-src"]
    for path in ContentSitemap().items():
        for src in re.findall(r'<iframe[^>]*\ssrc="(https://[^/"]+)', client.get(path).content.decode()):
            assert src in frames, f"{src} on {path}"


def test_permissions_policy_denies_what_the_site_does_not_use(client: Client):
    policy = client.get("/")["Permissions-Policy"]
    for feature in ("camera", "microphone", "geolocation", "payment", "usb", "browsing-topics"):
        assert f"{feature}=()" in policy
    assert 'fullscreen=(self "https://www.youtube-nocookie.com")' in policy
    assert "web-share=(self)" in policy


def test_pages_are_same_origin_but_static_files_can_be_embedded(client: Client):
    """Share cards and logos are meant to be shown on other sites."""
    assert client.get("/")["Cross-Origin-Resource-Policy"] == "same-origin"
    card = client.get("/static/images/other/opengraph.jpg")
    assert card["Cross-Origin-Resource-Policy"] == "cross-origin"


def test_no_embedder_policy(client: Client):
    """require-corp would block the YouTube and OpenStreetMap iframes."""
    assert "Cross-Origin-Embedder-Policy" not in client.get("/")


def test_the_report_endpoint_is_not_in_production(client: Client):
    report = '{"csp-report": {"violated-directive": "script-src"}}'
    response = client.post("/csp-report/", report, content_type="application/csp-report")
    assert response.status_code != HTTPStatus.NO_CONTENT
