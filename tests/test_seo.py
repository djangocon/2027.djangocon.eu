"""robots.txt, sitemap.xml, the consent-gated analytics tag, and the served markup."""

import json
import re
import shutil
from http import HTTPStatus
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.test import Client
from PIL import Image

from djangocon.site import sitemaps
from djangocon.site.sitemaps import ContentSitemap
from djangocon.site.utils.content import DESCRIPTION_LENGTH
from djangocon.site.utils.content import MIN_DESCRIPTION_LENGTH
from djangocon.site.utils.content import content_dir
from djangocon.site.utils.schedule import get_schedule


def _locs(body: str) -> list[str]:
    return re.findall(r"<loc>(.*?)</loc>", body)


class TestRobotsTxt:
    def test_served_as_plain_text(self, client: Client):
        response = client.get("/robots.txt")
        assert response.status_code == HTTPStatus.OK
        assert response["Content-Type"].startswith("text/plain")

    def test_allows_crawling_and_points_at_the_sitemap(self, client: Client):
        body = client.get("/robots.txt").content.decode()
        assert "User-agent: *" in body
        assert "Allow: /" in body
        assert "Sitemap: http://testserver/sitemap.xml" in body

    def test_is_a_single_record(self, client: Client):
        """A blank line starts a new record, which would orphan the Disallow rules."""
        body = client.get("/robots.txt").content.decode()
        directives, _, sitemap = body.partition("\n\n")
        assert "" not in directives.split("\n")
        assert sitemap.startswith("Sitemap:")


class TestSitemap:
    def test_served_as_xml(self, client: Client):
        response = client.get("/sitemap.xml")
        assert response.status_code == HTTPStatus.OK
        assert "xml" in response["Content-Type"]

    def test_lists_the_content_pages(self, client: Client):
        locs = _locs(client.get("/sitemap.xml").content.decode())
        assert "https://testserver/" in locs
        assert "https://testserver/talks/cfp/" in locs
        assert "https://testserver/information/venue/" in locs
        assert "https://testserver/sponsors/sponsors/" in locs

    def test_excludes_the_home_redirect(self, client: Client):
        """/home/ is a permanent redirect to /; only the canonical URL belongs here."""
        assert "https://testserver/home/" not in _locs(client.get("/sitemap.xml").content.decode())

    def test_every_url_is_actually_served(self, client: Client):
        """A sitemap that advertises a 404 is worse than no sitemap."""
        for loc in _locs(client.get("/sitemap.xml").content.decode()):
            path = loc.replace("https://testserver", "")
            assert client.get(path).status_code == HTTPStatus.OK, f"{path} is in the sitemap but does not render"

    def test_home_page_ranks_highest(self, client: Client):
        body = client.get("/sitemap.xml").content.decode()
        home = re.search(
            r"<loc>https://testserver/</loc>"
            r"<lastmod>[^<]*</lastmod><changefreq>[^<]*</changefreq>"
            r"<priority>([\d.]+)</priority>",
            body,
        )
        assert home is not None
        assert float(home.group(1)) == 1.0


class TestAnalytics:
    def test_absent_when_no_measurement_id_is_configured(self, client: Client, settings):
        """Local development and CI must not ship a tag or a banner."""
        settings.GA4_MEASUREMENT_ID = ""
        html = client.get("/").content.decode()
        assert "cookie-banner" not in html
        assert "googletagmanager" not in html

    def test_banner_shown_when_configured(self, client: Client, settings):
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        html = client.get("/").content.decode()
        assert "cookie-banner" in html
        assert "cookie-accept" in html
        assert "cookie-decline" in html

    def test_tag_is_not_loaded_before_consent(self, client: Client, settings):
        """gtag.js must only be injected by the accept handler, never by the markup."""
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        html = client.get("/").content.decode()
        assert 'src="https://www.googletagmanager.com' not in html

    def test_tag_setup_is_in_the_head(self, client: Client, settings):
        """Google's gtag.js install guide puts the tag in <head>."""
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        html = client.get("/").content.decode()
        head = html[: html.index("</head>")]
        assert re.search(r'<script src="[^"]*consent\.min\.js"\s+data-measurement-id="G-TESTID1234"', head)

    def test_banner_markup_is_in_the_body(self, client: Client, settings):
        """A <div> cannot live in <head>, so the UI half goes after it."""
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        html = client.get("/").content.decode()
        assert html.index('id="cookie-banner"') > html.index("</head>")

    def test_no_inline_scripts(self, client: Client, settings):
        """The Content-Security-Policy allows scripts from files only; JSON data blocks are not run."""
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        for path in ContentSitemap().items():
            html = client.get(path).content.decode()
            for attributes in re.findall(r"<script\b([^>]*)>", html):
                assert "src=" in attributes or 'type="application/' in attributes, f"inline script on {path}"

    def test_no_noscript_fallback(self, client: Client, settings):
        """That is a GTM pattern; GA4 measures only in JS, so it would be dead markup."""
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        assert "<noscript" not in client.get("/").content.decode()

    def test_banner_links_to_the_privacy_guide(self, client: Client, settings):
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        html = client.get("/").content.decode()
        assert "/conduct/privacy_guide/" in html


class TestTicketLinkTracking:
    """Clicks through to the Pretix shop, measured as select_ticket_link (static/js/consent.js)."""

    SCRIPT = Path(finders.find("js/consent.js")).read_text(encoding="utf-8")

    def test_tracker_is_part_of_the_consent_script(self):
        assert "select_ticket_link" in self.SCRIPT

    def test_absent_when_no_measurement_id_is_configured(self, client: Client, settings):
        """No tag means nothing to report to, so the script must not ship either."""
        settings.GA4_MEASUREMENT_ID = ""
        assert "consent.min.js" not in client.get("/").content.decode()

    def test_matches_the_configured_shop_host(self, client: Client, settings):
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        settings.PRETIX_HOST = "pretix.example.org"
        html = client.get("/").content.decode()
        assert 'data-pretix-host="pretix.example.org"' in html

    def test_sends_the_hit_by_beacon(self):
        """A plain request would be cancelled when the click navigates away."""
        assert "'beacon'" in self.SCRIPT

    def test_does_not_use_the_ecommerce_funnel_events(self):
        """The purchase happens on Pretix, so we cannot honestly report a checkout."""
        assert "begin_checkout" not in self.SCRIPT
        assert "purchase" not in self.SCRIPT

    def test_the_home_page_actually_links_to_that_host(self, client: Client, settings):
        """The tracker matches on the host, so a drifted link would go unmeasured."""
        settings.GA4_MEASUREMENT_ID = "G-TESTID1234"
        html = client.get("/").content.decode()
        assert f"https://{settings.PRETIX_HOST}/" in html


class TestServedMarkup:
    def test_no_html_comments_on_any_page(self, client: Client):
        """Notes for whoever edits the content belong in the template, not in the page.

        A {% comment %} block is stripped when Django renders, but an HTML
        comment in a content .md file is passed straight through by Markdown
        and served to the browser, where it shows up in view-source.
        """
        for path in ContentSitemap().items():
            html = client.get(path).content.decode()
            assert "<!--" not in html, f"HTML comment served on {path}"


class TestSocialCard:
    def test_image_declares_its_size(self, client: Client):
        html = client.get("/").content.decode()
        width = int(re.search(r'og:image:width" content="(\d+)"', html).group(1))
        height = int(re.search(r'og:image:height" content="(\d+)"', html).group(1))
        with Image.open(finders.find("images/other/opengraph.jpg")) as image:
            assert image.size == (width, height)


class TestStructuredData:
    """schema.org JSON-LD: what makes the conference eligible for event results."""

    def _graph(self, client: Client, path: str = "/") -> list[dict]:
        html = client.get(path).content.decode()
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        return [node for block in blocks for node in json.loads(block)["@graph"]]

    def test_home_page_describes_the_event(self, client: Client):
        event = next(node for node in self._graph(client) if node["@type"] == "Event")
        assert event["startDate"] == "2027-02-17"
        assert event["endDate"] == "2027-02-21"
        assert event["location"][0]["address"]["addressLocality"] == "Innsbruck"
        assert event["offers"]["url"].startswith("https://pretix.")

    def test_is_valid_json_with_the_social_profiles(self, client: Client):
        organization = next(node for node in self._graph(client) if node["@type"] == "Organization")
        assert "https://github.com/djangocon/2027.djangocon.eu/" in organization["sameAs"]

    def test_lowest_price_matches_the_ticket_cards(self, client: Client):
        """Google drops event markup that disagrees with the visible page."""
        html = client.get("/").content.decode()
        prices = [int(p) for p in re.findall(r'<div class="price">(\d+)€</div>', html)]
        event = next(node for node in self._graph(client) if node["@type"] == "Event")
        assert int(event["offers"]["lowPrice"]) == min(prices)

    def test_the_event_is_only_described_on_the_home_page(self, client: Client):
        types = [node["@type"] for node in self._graph(client, "/information/venue/")]
        assert types == ["WebPage", "BreadcrumbList"]

    def test_every_page_describes_itself(self, client: Client):
        for path in ContentSitemap().items():
            if path == "/":
                continue
            graph = {node["@type"]: node for node in self._graph(client, path)}
            page = graph["WebPage"]
            assert page["url"] == f"https://2027.djangocon.eu{path}", path
            assert page["isPartOf"] == {"@id": "https://2027.djangocon.eu/#website"}
            assert page["about"] == {"@id": "https://2027.djangocon.eu/#event"}
            assert page["description"], path
            crumbs = graph["BreadcrumbList"]["itemListElement"]
            assert crumbs[0]["item"] == "https://2027.djangocon.eu/"
            assert crumbs[-1]["item"] == page["url"]

    def test_the_page_name_matches_the_title(self, client: Client):
        html = client.get("/information/venue/").content.decode()
        title = " ".join(re.search(r"<title>(.*?)</title>", html, re.S).group(1).split())
        (page,) = [node for node in self._graph(client, "/information/venue/") if node["@type"] == "WebPage"]
        assert page["name"] == title

    @pytest.fixture
    def released(self, tmp_path, settings):
        """A content tree whose schedule.json is a released timetable with one talk."""
        root = tmp_path / "content"
        shutil.copytree(content_dir(), root)
        talk = {
            "code": "KEY001",
            "title": "Key",
            "type": "Keynote",
            "abstract": "About it.",
            "room": "MAIN HALL",
            "start": "2027-02-17T09:00:00+01:00",
            "end": "2027-02-17T10:00:00+01:00",
            "url": "https://pretalx.example/talk/KEY001/",
            "speakers": [{"code": "P1", "name": "Speaker KEY001"}],
        }
        schedule = {"source": "schedule", "rooms": ["MAIN HALL"], "sessions": [talk]}
        (root / "schedule.json").write_text(json.dumps(schedule), encoding="utf-8")
        settings.CONTENT_DIR = root

    @pytest.mark.usefixtures("released")
    def test_a_talk_is_an_event_within_the_conference(self, client: Client):
        graph = {node["@type"]: node for node in self._graph(client, "/talks/KEY001/")}
        talk = graph["Event"]
        assert talk["name"] == "Key"
        assert talk["startDate"] == "2027-02-17T09:00:00+01:00"
        assert talk["superEvent"] == {"@id": "https://2027.djangocon.eu/#event"}
        assert talk["performer"] == [
            {
                "@type": "Person",
                "name": "Speaker KEY001",
                "@id": "https://2027.djangocon.eu/talks/speakers/speaker-key001/#person",
                "url": "https://2027.djangocon.eu/talks/speakers/speaker-key001/",
            }
        ]
        assert graph["WebPage"]["mainEntity"] == {"@id": talk["@id"]}
        names = [crumb["name"] for crumb in graph["BreadcrumbList"]["itemListElement"]]
        assert names == ["Home", "Schedule", "Key"]

    @pytest.mark.usefixtures("released")
    def test_a_speaker_page_is_a_profile_of_a_person(self, client: Client):
        url = "https://2027.djangocon.eu/talks/speakers/speaker-key001/"
        graph = {node["@type"]: node for node in self._graph(client, "/talks/speakers/speaker-key001/")}
        assert graph["ProfilePage"]["mainEntity"] == {"@id": f"{url}#person"}
        person = graph["Person"]
        assert person["@id"] == f"{url}#person"
        assert person["name"] == "Speaker KEY001"
        assert person["performerIn"] == [{"@id": "https://2027.djangocon.eu/talks/KEY001/#session"}]
        names = [crumb["name"] for crumb in graph["BreadcrumbList"]["itemListElement"]]
        assert names == ["Home", "Speakers", "Speaker KEY001"]

    def test_an_unscheduled_talk_is_not_an_event(self, client: Client):
        """Before the timetable a talk has no date, and an Event without startDate is invalid."""
        code = get_schedule().sessions[0].code
        if get_schedule().is_released:
            pytest.skip("the committed schedule is already released")
        types = [node["@type"] for node in self._graph(client, f"/talks/{code}/")]
        assert types == ["WebPage", "BreadcrumbList"]

    def test_error_pages_have_none(self, client: Client):
        assert self._graph(client, "/no-such-page/") == []


class TestMetaDescription:
    def _description(self, client: Client, path: str) -> str:
        html = client.get(path).content.decode()
        return re.search(r'<meta name="description"\s+content="([^"]*)"', html).group(1)

    def test_every_page_has_its_own(self, client: Client):
        """Identical descriptions make search engines treat pages as near-duplicates."""
        paths = ContentSitemap().items()
        descriptions = [self._description(client, path) for path in paths]
        duplicates = {d for d in descriptions if descriptions.count(d) > 1}
        assert not duplicates, f"shared meta description: {duplicates}"

    def test_fits_a_search_snippet(self, client: Client):
        for path in ContentSitemap().items():
            assert MIN_DESCRIPTION_LENGTH <= len(self._description(client, path)) <= DESCRIPTION_LENGTH, path

    def test_explicit_metadata_wins(self, client: Client):
        description = self._description(client, "/talks/cfp/")
        assert description.startswith("The DjangoCon Europe 2027 call for participation closed")

    def test_social_card_uses_the_same_text(self, client: Client):
        html = client.get("/information/venue/").content.decode()
        og = re.search(r'og:description"\s+content="([^"]*)"', html).group(1)
        assert og == self._description(client, "/information/venue/")

    def test_error_pages_fall_back_to_the_site_description(self, client: Client):
        html = client.get("/no-such-page/").content.decode()
        assert "The official Django conference in Europe" in html


class TestTitle:
    def _title(self, client: Client, path: str) -> str:
        html = client.get(path).content.decode()
        return " ".join(re.search(r"<title>(.*?)</title>", html, re.S).group(1).split())

    def test_home_names_the_place_and_dates(self, client: Client):
        title = self._title(client, "/")
        assert "Innsbruck" in title
        assert "February" in title

    def test_pages_lead_with_their_own_name(self, client: Client):
        assert self._title(client, "/information/venue/") == "Venue - DjangoCon Europe 2027"


class TestSitemapLastmod:
    """lastmod must follow content changes, not deploys."""

    def test_uses_the_last_commit_when_git_is_available(self):
        path = content_dir() / "talks" / "cfp" / "0_cfp.md"
        sitemaps._committed_at.cache_clear()
        committed = sitemaps._committed_at((path,))
        if committed is None:
            pytest.skip("no git history available here")
        assert sitemaps.last_changed([path]) == committed

    def test_falls_back_to_the_file_time_without_git(self, monkeypatch):
        path = content_dir() / "talks" / "cfp" / "0_cfp.md"
        monkeypatch.setattr(sitemaps, "_GIT", None)
        sitemaps._committed_at.cache_clear()
        try:
            assert sitemaps.last_changed([path]) == path.stat().st_mtime
        finally:
            sitemaps._committed_at.cache_clear()


class TestNotFoundPage:
    def test_is_a_real_404(self, client: Client):
        assert client.get("/no-such-page/").status_code == HTTPStatus.NOT_FOUND
        assert client.get("/no/such/deep/page/").status_code == HTTPStatus.NOT_FOUND

    def test_has_exactly_one_h1_and_no_exception_name(self, client: Client):
        html = client.get("/no/such/deep/page/").content.decode()
        assert html.count("<h1") == 1
        assert "Resolver404" not in html
        assert "Http404" not in html

    def test_points_somewhere_useful(self, client: Client):
        html = client.get("/no-such-page/").content.decode()
        assert 'href="/"' in html
        assert 'href="/talks/cfp/"' in html

    def test_social_title_has_no_dangling_separator(self, client: Client):
        html = client.get("/no-such-page/").content.decode()
        assert re.search(r'og:title"\s+content="DjangoCon Europe 2027"', html)
