"""Talk recordings: content/recordings.json, the talk page's player and the schedule's marker."""

import json
import re
import shutil
from http import HTTPStatus

import pytest
from django.test import Client

from djangocon.site.utils.content import content_dir
from djangocon.site.utils.content import load_json
from djangocon.site.utils.schedule import RECORDINGS_FILE
from djangocon.site.utils.schedule import get_schedule
from djangocon.site.utils.schedule import youtube_id

VIDEO = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "value",
    [
        VIDEO,
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"https://youtube.com/watch?feature=share&v={VIDEO}&t=42",
        f"https://m.youtube.com/watch?v={VIDEO}",
        f"https://youtu.be/{VIDEO}",
        f"https://youtu.be/{VIDEO}?si=abc&t=10",
        f"https://www.youtube.com/live/{VIDEO}",
        f"https://www.youtube.com/embed/{VIDEO}",
        f"  https://youtu.be/{VIDEO}\n",
    ],
)
def test_youtube_id_reads_every_kind_of_link(value):
    assert youtube_id(value) == VIDEO


@pytest.mark.parametrize(
    "value",
    [
        "",
        "https://youtube.com/user/djangoconeurope/",
        "https://www.youtube.com/playlist?list=PLabc",
        f"https://vimeo.com/{VIDEO}",
        f"https://evil.example/youtu.be/{VIDEO}",
        f"https://youtu.be/{VIDEO}x",
        "too-short",
    ],
)
def test_youtube_id_refuses_anything_else(value):
    assert youtube_id(value) == ""


def test_committed_recordings_are_youtube_videos_of_real_talks():
    """The guard for editors: a typo in recordings.json fails CI instead of quietly missing."""
    videos = load_json(RECORDINGS_FILE)["videos"]
    codes = {session.code for session in get_schedule().sessions}
    for code, url in videos.items():
        assert youtube_id(url), f"{code}: {url!r} is not a YouTube video link"
        assert code in codes, f"{code} is not a talk in schedule.json"


@pytest.fixture
def recorded(tmp_path, settings):
    """A copy of the content tree where the first session has a recording."""
    root = tmp_path / "content"
    shutil.copytree(content_dir(), root)
    settings.CONTENT_DIR = root
    session = get_schedule().sessions[0]
    (root / RECORDINGS_FILE).write_text(
        json.dumps({"videos": {session.code: f"https://youtu.be/{VIDEO}"}}), encoding="utf-8"
    )
    return session


def test_the_talk_page_plays_the_recording(client: Client, recorded):
    html = client.get(f"/talks/{recorded.code}/").content.decode()
    assert 'id="recording"' in html
    assert f'href="https://www.youtube.com/watch?v={VIDEO}"' in html
    assert f'data-video="{VIDEO}"' in html
    # Only the thumbnail loads up front; the player waits for a click.
    assert "<iframe" not in html


def test_the_schedule_marks_talks_with_a_video(client: Client, recorded):
    html = client.get("/talks/schedule/").content.decode()
    assert f'href="/talks/{recorded.code}/#recording"' in html
    assert html.count('class="session-video"') == 1


def _json_ld(html: str) -> list[dict]:
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
    return [node for block in blocks for node in json.loads(block)["@graph"]]


def _videos(html: str) -> list[dict]:
    return [node for node in _json_ld(html) if node["@type"] == "VideoObject"]


def test_the_talk_page_describes_the_video_to_search_engines(client: Client, recorded):
    html = client.get(f"/talks/{recorded.code}/").content.decode()
    (video,) = _videos(html)
    (page,) = [node for node in _json_ld(html) if node["@type"] == "WebPage"]
    assert page["video"] == {"@id": video["@id"]}
    assert video["name"] == recorded.title
    assert video["description"]
    assert video["thumbnailUrl"] == [f"https://i.ytimg.com/vi/{VIDEO}/hqdefault.jpg"]
    assert video["embedUrl"] == f"https://www.youtube-nocookie.com/embed/{VIDEO}"
    assert video["url"] == f"https://2027.djangocon.eu/talks/{recorded.code}/"
    assert [actor["name"] for actor in video["actor"]] == [s.name for s in recorded.speakers]


def test_talks_without_a_recording_have_no_player(client: Client, recorded):
    other = get_schedule().sessions[1]
    html = client.get(f"/talks/{other.code}/").content.decode()
    assert 'id="recording"' not in html
    assert "i.ytimg.com" not in html
    assert _videos(html) == []


def test_a_bad_link_is_left_out_rather_than_breaking_the_page(client: Client, recorded, settings):
    (settings.CONTENT_DIR / RECORDINGS_FILE).write_text(
        json.dumps({"videos": {recorded.code: "https://example.com/not-a-video"}}), encoding="utf-8"
    )
    response = client.get(f"/talks/{recorded.code}/")
    assert response.status_code == HTTPStatus.OK
    assert 'id="recording"' not in response.content.decode()
