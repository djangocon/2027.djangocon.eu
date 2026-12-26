"""The Content-Security-Policy header, and the markup it relies on."""

import re
from http import HTTPStatus

import pytest
from django.test import Client
from django.utils.csp import CSP

from config.settings import base
from djangocon.site.security_headers import YOUTUBE
from djangocon.site.sitemaps import ContentSitemap

POLICY = {name: [str(source) for source in sources] for name, sources in base.SECURE_CSP.items()}


def _policy(response, header: str = CSP.HEADER_ENFORCE) -> dict[str, list[str]]:
    directives = (part.split() for part in response[header].split(";"))
    return {name: sources for name, *sources in directives}


@pytest.fixture
def production(settings):
    """The tests run on the local settings, which only report; production sends what base.py says."""
    settings.SECURE_CSP = base.SECURE_CSP
    settings.SECURE_CSP_REPORT_ONLY = getattr(base, "SECURE_CSP_REPORT_ONLY", {})


@pytest.mark.usefixtures("production")
def test_enforced_in_production(client: Client):
    response = client.get("/")
    assert CSP.HEADER_ENFORCE in response
    assert CSP.HEADER_REPORT_ONLY not in response


def test_only_reported_in_development(client: Client):
    """browser-sync injects an inline script, so the local settings block nothing and log instead."""
    response = client.get("/")
    assert CSP.HEADER_ENFORCE not in response
    assert _policy(response, CSP.HEADER_REPORT_ONLY) == {**POLICY, "report-uri": ["/csp-report/"]}


@pytest.mark.parametrize("directive", ["script-src", "style-src"])
def test_nothing_inline_is_allowed(directive):
    sources = POLICY[directive]
    assert CSP.UNSAFE_INLINE not in sources
    assert CSP.UNSAFE_EVAL not in sources
    assert CSP.NONCE not in sources


@pytest.mark.usefixtures("production")
def test_every_page_has_it(client: Client):
    for path in ContentSitemap().items():
        assert _policy(client.get(path)) == POLICY, path


@pytest.mark.usefixtures("production")
def test_pages_that_are_not_found_and_static_files_have_it_too(client: Client):
    assert _policy(client.get("/no/such-page/")) == POLICY
    assert _policy(client.get("/static/images/other/opengraph.jpg")) == POLICY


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
    for feature in ("camera", "microphone", "geolocation", "payment", "usb"):
        assert f"{feature}=()" in policy
    # Chrome dropped the Topics API and now reports the name as an error in the console.
    assert "browsing-topics" not in policy
    assert 'fullscreen=(self "https://www.youtube-nocookie.com")' in policy
    assert "web-share=(self)" in policy


def test_the_player_the_permissions_are_for_is_one_the_policy_lets_in():
    assert YOUTUBE in POLICY["frame-src"]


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
