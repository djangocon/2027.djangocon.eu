"""The deployed commit in the footer (djangocon/site/utils/version.py)."""

import pytest
from django.test import Client

from djangocon.site.utils import version

SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER = "fedcba9876543210fedcba9876543210fedcba98"


@pytest.fixture
def checkout(tmp_path, settings, monkeypatch):
    """An empty project root to lay a .git out in, with no environment override."""
    monkeypatch.delenv(version.ENV_VAR, raising=False)
    settings.BASE_DIR = tmp_path
    version.deployed_commit.cache_clear()
    yield tmp_path / ".git"
    version.deployed_commit.cache_clear()


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class TestDeployedCommit:
    def test_from_the_branch_ref(self, checkout):
        _write(checkout / "HEAD", "ref: refs/heads/main\n")
        _write(checkout / "refs/heads/main", f"{SHA}\n")
        assert version.deployed_commit() == SHA

    def test_from_packed_refs(self, checkout):
        _write(checkout / "HEAD", "ref: refs/heads/main\n")
        _write(
            checkout / "packed-refs", f"# pack-refs with: peeled\n{OTHER} refs/heads/other\n{SHA} refs/heads/main\n"
        )
        assert version.deployed_commit() == SHA

    def test_from_a_detached_head(self, checkout):
        _write(checkout / "HEAD", f"{SHA}\n")
        assert version.deployed_commit() == SHA

    def test_the_environment_wins(self, checkout, monkeypatch):
        _write(checkout / "HEAD", f"{SHA}\n")
        monkeypatch.setenv(version.ENV_VAR, OTHER.upper())
        assert version.deployed_commit() == OTHER

    def test_nothing_without_a_checkout(self, checkout):
        assert version.deployed_commit() == ""

    def test_nothing_from_garbage(self, checkout, monkeypatch):
        monkeypatch.setenv(version.ENV_VAR, "not-a-commit")
        assert version.deployed_commit() == ""


class TestFooter:
    def test_links_the_short_hash_to_the_commit(self, client: Client, checkout):
        _write(checkout / "HEAD", f"{SHA}\n")
        html = client.get("/").content.decode()
        assert f'commit/{SHA}"><code>{SHA[:7]}</code>' in html

    def test_left_out_when_unknown(self, client: Client, checkout):
        assert "footer-version" not in client.get("/").content.decode()
