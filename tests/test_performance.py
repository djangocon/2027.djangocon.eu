"""What the served pages cost to load: asset bundles, images, caching."""

import re
from http import HTTPStatus
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import Client

from djangocon.site.sitemaps import ContentSitemap
from djangocon.site.utils import content


class TestAssetBundles:
    def test_pages_load_the_minified_bundles(self, client: Client):
        """The sources sit next to the built .min files; only the latter should reach visitors."""
        html = client.get("/").content.decode()
        for href in re.findall(r'(?:href|src)="([^"]+\.(?:css|js))"', html):
            if href.startswith("/static/"):
                assert ".min." in href, f"unminified asset served: {href}"


class TestTrimmedBootstrap:
    """_bootstrap.scss compiles only the utilities the markup uses."""

    UTILITY = re.compile(
        r"(?:d|flex|justify-content|align-(?:items|self|content)|gap|row-gap|column-gap|order"
        r"|[mp][tbsexy]?|text|w|h|mw|mh|vw|vh|fw|fs|fst|lh|position|top|bottom|start|end"
        r"|bg|border|rounded|shadow|opacity|overflow|float|z|user-select|pe)-[a-z0-9-]+"
    )

    def test_every_utility_class_used_is_compiled(self):
        css = Path(finders.find("css/project.min.css")).read_text(encoding="utf-8")
        sources = [*Path("djangocon/templates").rglob("*.html"), *content.content_dir().rglob("*.md")]
        missing = set()
        for path in sources:
            for attr in re.findall(r'class="([^"]*)"', path.read_text(encoding="utf-8")):
                for token in attr.split():
                    if self.UTILITY.fullmatch(token) and not re.search(rf"\.{re.escape(token)}[^a-zA-Z0-9_-]", css):
                        missing.add(f"{token} ({path.name})")
        assert not missing, f"add the utility to $utilities in _bootstrap.scss: {sorted(missing)}"


class TestContentStaticUrls:
    """Hand-written /static/ URLs in content files go through the storage."""

    def test_rewritten_to_the_storage_url(self, monkeypatch):
        monkeypatch.setattr(content, "static", lambda path: f"/static/{path.replace('.', '.abc123.', 1)}")
        html = (
            '<img src="/static/images/a.png" srcset="/static/images/a.png 1x, /static/images/b.png 2x">'
            '<a href="/static/docs/x.pdf">x</a>'
        )
        assert content.resolve_static_urls(html) == (
            '<img src="/static/images/a.abc123.png" srcset="/static/images/a.abc123.png 1x, '
            '/static/images/b.abc123.png 2x"><a href="/static/docs/x.abc123.pdf">x</a>'
        )

    def test_missing_file_is_left_alone(self, monkeypatch):
        def strict(path):
            raise ValueError(path)

        monkeypatch.setattr(content, "static", strict)
        assert content.resolve_static_urls('<img src="/static/nope.png">') == '<img src="/static/nope.png">'

    def test_every_referenced_file_exists(self):
        """A typo would otherwise ship a broken image and an uncached URL."""
        for path in content.content_dir().rglob("*.md"):
            for ref in re.findall(r"/static/([^\s\"'(),?#]+)", path.read_text(encoding="utf-8")):
                assert finders.find(ref), f"{path.name} references missing static file {ref}"


class TestHeroImage:
    """The mountain silhouette is the home page's LCP element."""

    def _hero(self, client: Client) -> str:
        html = client.get("/").content.decode()
        return re.search(r"<img[^>]*hero-mountain-img[^>]*>", html, re.S).group(0)

    def test_fetched_at_high_priority(self, client: Client):
        tag = self._hero(client)
        assert 'fetchpriority="high"' in tag
        assert "loading=" not in tag, "the LCP image must never be lazy-loaded"

    def test_reserves_its_space(self, client: Client):
        tag = self._hero(client)
        assert 'width="' in tag
        assert 'height="' in tag

    def test_offers_narrower_copies(self, client: Client):
        assert "1200w" in self._hero(client)


class TestPastEditions:
    """The photo strip sits below the fold on the home page."""

    def test_photos_are_lazy_sized_and_responsive(self, client: Client):
        html = client.get("/").content.decode()
        tags = re.findall(r'<a class="edition".*?(<img.*?>)', html, re.S)
        assert tags
        for tag in tags:
            assert 'loading="lazy"' in tag
            assert 'width="' in tag
            assert 'height="' in tag
            assert "srcset=" in tag
            assert ".png" not in tag


class TestTrailer:
    """The 2026 clip on the home page: below the fold and silent, so it must not cost a visitor who never sees it."""

    def _video(self, client: Client) -> str:
        html = client.get("/").content.decode()
        return re.search(r"<video[^>]*data-trailer-loop[^>]*>.*?</video>", html, re.S).group(0)

    def test_loads_nothing_until_it_plays(self, client: Client):
        tag = self._video(client)
        assert 'preload="none"' in tag
        assert "autoplay" not in tag, "the script starts it on screen, unless the visitor wants less motion"
        assert "poster=" in tag

    def test_is_silent_and_inline(self, client: Client):
        tag = self._video(client)
        assert "muted" in tag
        assert "playsinline" in tag

    def test_offers_webm_and_mp4(self, client: Client):
        tag = self._video(client)
        assert tag.index("video/webm") < tag.index("video/mp4"), "browsers take the first source they can play"
        assert 'codecs="av01' in tag, "browsers without AV1 must skip to the MP4"

    def test_trailer_link_works_without_javascript(self, client: Client):
        html = client.get("/").content.decode()
        assert 'href="https://www.youtube.com/watch?v=TzCugUhaIZc"' in html


class TestFonts:
    def test_no_third_party_font_requests(self):
        """Google Fonts would send every visitor's IP to Google before any consent."""
        css = Path(finders.find("css/project.min.css")).read_text(encoding="utf-8")
        assert "fonts.googleapis.com" not in css
        assert "fonts.gstatic.com" not in css

    def test_every_font_face_file_exists(self):
        css = Path(finders.find("css/project.min.css")).read_text(encoding="utf-8")
        files = re.findall(r"url\(\.\./fonts/([^)]+)\)", css)
        assert files
        for name in files:
            assert finders.find(f"fonts/{name}"), f"missing font file {name}"

    def test_preloaded_fonts_are_declared_in_the_css(self, client: Client):
        """A preload nothing uses is a wasted download (and a console warning)."""
        css = Path(finders.find("css/project.min.css")).read_text(encoding="utf-8")
        html = client.get("/").content.decode()
        preloads = re.findall(r'<link rel="preload"\s+href="/static/fonts/([^"]+)"', html)
        assert preloads
        for name in preloads:
            assert f"../fonts/{name}" in css


class TestConditionalGet:
    def test_pages_carry_an_etag(self, client: Client):
        assert client.get("/information/venue/").has_header("ETag")

    def test_unchanged_page_revalidates_with_304(self, client: Client):
        etag = client.get("/information/venue/")["ETag"]
        response = client.get("/information/venue/", headers={"if-none-match": etag})
        assert response.status_code == HTTPStatus.NOT_MODIFIED
        assert response.content == b""


class TestMediaWeight:
    """No page may pull in a heavy image: this is what let 9.8 MB of PNGs ship."""

    MAX_BYTES = 300 * 1024
    # A video only loads once it is on screen, and never for visitors who asked for less motion or data.
    MAX_VIDEO_BYTES = 2 * 1024 * 1024
    MEDIA = re.compile(r"\.(?:png|jpe?g|gif|webp|avif|svg|mp4|webm)$")

    def _referenced(self, client: Client) -> set[str]:
        paths = set()
        for page in [*ContentSitemap().items(), "/no-such-page/"]:
            html = client.get(page).content.decode()
            urls = re.findall(r'(?:src|href|content)="(?:https://2027\.djangocon\.eu)?/static/([^"?#]+)"', html)
            for srcset in re.findall(r'srcset="([^"]+)"', html):
                urls += re.findall(r"/static/(\S+)", srcset)
            paths.update(url for url in urls if self.MEDIA.search(url))
        return paths

    def test_every_referenced_image_is_light(self, client: Client):
        referenced = self._referenced(client)
        assert referenced
        heavy = {}
        for url in referenced:
            found = finders.find(url)
            assert found, f"missing static file {url}"
            size = Path(found).stat().st_size
            limit = self.MAX_VIDEO_BYTES if url.endswith((".mp4", ".webm")) else self.MAX_BYTES
            if size > limit:
                heavy[url] = f"{size // 1024} KB, over {limit // 1024} KB"
        assert not heavy, f"too heavy, see README 'Images': {heavy}"
