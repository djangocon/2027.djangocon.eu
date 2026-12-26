"""The design the T-shirt page puts on its 3D shirt, if there is one yet.

Adding static/images/tshirt/front.svg (or .png, .webp) is what makes the viewer
appear; a back print next to it is optional. Until then the page is text only.
static/images/tshirt/sample/ holds a made-up design to work on the viewer with.
"""

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

DESIGNS = Path(settings.APPS_DIR) / "static/images/tshirt"
FORMATS = ("svg", "png", "webp")


@dataclass(frozen=True)
class Design:
    """The prints, as paths for ``{% static %}``; ``back`` is empty for a plain back."""

    front: str
    back: str
    is_sample: bool


def _print(directory: Path, side: str) -> str:
    for extension in FORMATS:
        path = directory / f"{side}.{extension}"
        if path.is_file():
            return f"images/tshirt/{path.relative_to(DESIGNS).as_posix()}"
    return ""


def get_design(*, sample: bool = False) -> Design | None:
    directory = DESIGNS / "sample" if sample else DESIGNS
    front = _print(directory, "front")
    return Design(front, _print(directory, "back"), sample) if front else None
