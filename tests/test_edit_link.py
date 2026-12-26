"""The "edit this page" link in the footer (content.edit_url and modules/footer.html).

Every page whose source is in the repository says where: the Markdown of a
content page, or the template of a page whose words come from pretalx.
"""

from http import HTTPStatus

import pytest
from django.test import Client

from djangocon.site.sitemaps import ContentSitemap
from djangocon.site.utils import content
from djangocon.site.utils.schedule import get_schedule

REPOSITORY = "https://github.com/djangocon/2027.djangocon.eu"


def _edit_link(html: str) -> str:
    marker = 'class="footer-edit"'
    if marker not in html:
        return ""
    return html[: html.index(marker)].rsplit('href="', 1)[1].split('"', 1)[0]


class TestEditLink:
    def test_a_page_of_one_file_opens_that_file_to_edit(self, client: Client):
        html = client.get("/conduct/code_of_conduct/").content.decode()
        assert (
            _edit_link(html)
            == f"{REPOSITORY}/edit/main/djangocon/content/conduct/code_of_conduct/code_of_conduct.md"
        )

    def test_a_page_of_several_sections_opens_their_folder(self, client: Client):
        html = client.get("/talks/cfp/").content.decode()
        assert _edit_link(html) == f"{REPOSITORY}/tree/main/djangocon/content/talks/cfp"

    def test_the_home_page_opens_its_folder(self, client: Client):
        assert _edit_link(client.get("/").content.decode()) == f"{REPOSITORY}/tree/main/djangocon/content/home"

    def test_a_talk_and_a_speaker_open_their_template(self, client: Client):
        session = get_schedule().sessions[0]
        talk = client.get(f"/talks/{session.code}/").content.decode()
        assert _edit_link(talk) == f"{REPOSITORY}/edit/main/djangocon/templates/pages/talk.html"
        profile = get_schedule().profiles[0]
        speaker = client.get(f"/talks/speakers/{profile.slug}/").content.decode()
        assert _edit_link(speaker) == f"{REPOSITORY}/edit/main/djangocon/templates/pages/speaker.html"

    def test_every_content_page_has_one(self, client: Client):
        paths = ContentSitemap().items()
        assert paths
        missing = [path for path in paths if not _edit_link(client.get(path).content.decode())]
        assert missing == []

    def test_a_page_that_is_not_there_has_none(self, client: Client):
        response = client.get("/no/such-page/")
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert _edit_link(response.content.decode()) == ""


class TestEditUrl:
    def test_a_file_is_edited_and_a_folder_is_listed(self):
        assert content.edit_url("README.md") == f"{REPOSITORY}/edit/main/README.md"
        assert content.edit_url("djangocon/content", folder=True) == f"{REPOSITORY}/tree/main/djangocon/content"

    def test_no_repository_no_link(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(content, "get_navigation", lambda: {"social_media": {}})
        assert content.edit_url("README.md") == ""
