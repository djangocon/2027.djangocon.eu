"""The commit the running site was deployed from, shown in the footer.

Found once, when the process starts (a deploy restarts it), from the first of:

1. the ``DJANGO_GIT_COMMIT`` environment variable, for a host that deploys
   without a git checkout (a container image, an archive);
2. the ``.git`` directory of the checkout the site runs from, read as files,
   so the host needs no ``git`` binary: ``HEAD``, then the branch's ref file
   or ``packed-refs``.

If neither gives a commit, the footer just leaves the line out.
"""

import os
import re
from functools import cache
from pathlib import Path

from django.conf import settings

ENV_VAR = "DJANGO_GIT_COMMIT"
SHA = re.compile(r"^[0-9a-f]{40}$")


def _from_git(git_dir: Path) -> str:
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head  # a detached HEAD holds the commit itself
        ref = head.removeprefix("ref: ")
        ref_file = git_dir / ref
        if ref_file.exists():
            return ref_file.read_text(encoding="utf-8").strip()
        for line in (git_dir / "packed-refs").read_text(encoding="utf-8").splitlines():
            sha, _, name = line.partition(" ")
            if name == ref:
                return sha
    except OSError:
        pass
    return ""


@cache
def deployed_commit() -> str:
    """The full commit hash, or "" when it cannot be found."""
    commit = os.environ.get(ENV_VAR, "").strip().lower()
    if not commit:
        commit = _from_git(Path(settings.BASE_DIR) / ".git")
    return commit if SHA.match(commit) else ""
