"""Share cards: the 1200x630 image a talk link unfurls into on social media.

Drawn by ``manage.py fetch_schedule`` and committed under
``static/images/og/talks/`` (see ``Session.card``), so production serves plain static files and never
needs Pillow. A speaker who shares their talk link gets a card with their
title and name on it instead of the generic site image, which is the point:
every share is an announcement of the talk and of the conference.

The fonts are the site's own (Anton for the title, Lato for the rest). They
ship as separate latin and latin-ext subsets, so text is drawn in runs that
switch to the subset holding each character -- otherwise a speaker called
"Dvořák" would get a box for the "ř".
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

from django.conf import settings
from django.utils import timezone

if TYPE_CHECKING:
    from PIL import ImageDraw
    from PIL import ImageFont

    from djangocon.site.utils.schedule import Session

WIDTH, HEIGHT = 1200, 630
MARGIN = 72

INK = (25, 25, 25)
PAPER = (230, 229, 231)
MUTED = (176, 176, 176)
ACCENT = (208, 91, 98)  # $accent-light: the brand red that holds contrast on ink

STATIC = Path(settings.APPS_DIR) / "static"
FONTS = STATIC / "fonts"
MOUNTAIN = STATIC / "images" / "other" / "mountain_innsbruck-1200.png"

ANTON = ("anton-400-latin.woff2", "anton-400-latin-ext.woff2")
LATO_BOLD = ("lato-700-latin.woff2", "lato-700-latin-ext.woff2")
LATO = ("lato-400-latin.woff2", "lato-400-latin-ext.woff2")


@cache
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    from PIL import ImageFont  # noqa: PLC0415 -- Pillow is a dev-only dependency

    return ImageFont.truetype(str(FONTS / name), size)


@cache
def _has_glyph(name: str, char: str) -> bool:
    """Whether the font file draws ``char`` as something other than its 'missing' box."""
    if char.isspace():
        return True
    font = _font(name, 40)
    missing = font.getmask("￿")
    mask = font.getmask(char)
    return mask.size != missing.size or bytes(mask) != bytes(missing)


def _runs(text: str, family: tuple[str, ...]) -> list[tuple[str, str]]:
    """Split ``text`` into (font file, text) runs, each using the first subset that has the glyphs."""
    runs: list[tuple[str, str]] = []
    for char in text:
        name = next((n for n in family if _has_glyph(n, char)), family[0])
        if runs and runs[-1][0] == name:
            runs[-1] = (name, runs[-1][1] + char)
        else:
            runs.append((name, char))
    return runs


def text_width(text: str, family: tuple[str, ...], size: int) -> float:
    return sum(_font(name, size).getlength(run) for name, run in _runs(text, family))


def draw_text(draw: ImageDraw.ImageDraw, xy, text: str, font: tuple[tuple[str, ...], int], fill) -> float:
    """Draw ``text`` in ``font`` (family, size) with its baseline-left at ``xy``; returns the width drawn."""
    family, size = font
    x, y = xy
    for name, run in _runs(text, family):
        font = _font(name, size)
        draw.text((x, y), run, font=font, fill=fill, anchor="ls")
        x += font.getlength(run)
    return x - xy[0]


def wrap(text: str, family: tuple[str, ...], size: int, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and text_width(f"{lines[-1]} {word}", family, size) <= width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


def fit(text: str, family: tuple[str, ...], width: int, max_lines: int, sizes: range) -> tuple[int, list[str]]:
    """The largest size in ``sizes`` at which ``text`` wraps into ``max_lines``; else the smallest, cut short."""
    for size in sizes:
        lines = wrap(text, family, size, width)
        if len(lines) <= max_lines and all(text_width(line, family, size) <= width for line in lines):
            return size, lines
    size = sizes[-1]
    lines = wrap(text, family, size, width)[:max_lines]
    while lines and text_width(lines[-1] + "...", family, size) > width:
        lines[-1] = lines[-1].rsplit(" ", 1)[0] if " " in lines[-1] else lines[-1][:-1]
    lines[-1] += "..."
    return size, lines


def _when(session: Session) -> str:
    if not session.is_scheduled:
        return "Innsbruck · 17–19 February 2027"  # noqa: RUF001 -- an en dash is right for a range
    start = timezone.localtime(session.start)
    parts = [f"{start:%A} {start.day} {start:%B}", f"{start:%H:%M}"]
    if session.room:
        parts.append(session.room.title())
    return " · ".join(parts)


def _avatar(path: Path, diameter: int):
    from PIL import Image  # noqa: PLC0415
    from PIL import ImageDraw  # noqa: PLC0415
    from PIL import ImageOps  # noqa: PLC0415

    image = ImageOps.fit(Image.open(path).convert("RGB"), (diameter * 2, diameter * 2))
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, *image.size), fill=255)
    image.putalpha(mask)
    return image.resize((diameter, diameter))


def _pill(size: tuple[int, int], radius: int, stroke: int):
    """An outlined, rounded label box with smooth edges.

    Pillow draws shapes without anti-aliasing, so a rounded outline drawn
    straight onto the card has stair-stepped corners. It is drawn at 4x on its
    own layer and scaled down instead, the same trick _avatar uses for circles.
    """
    from PIL import Image  # noqa: PLC0415
    from PIL import ImageDraw  # noqa: PLC0415

    factor = 4
    w, h = size
    layer = Image.new("RGBA", (w * factor, h * factor), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(
        (0, 0, w * factor - 1, h * factor - 1),
        radius=radius * factor,
        outline=(*ACCENT, 255),
        width=stroke * factor,
    )
    return layer.resize(size, Image.Resampling.LANCZOS)


def draw_card(session: Session, out: Path) -> None:
    from PIL import Image  # noqa: PLC0415
    from PIL import ImageDraw  # noqa: PLC0415

    card = Image.new("RGB", (WIDTH, HEIGHT), INK)

    # The Nordkette ridge along the bottom, dimmed so the text above it wins.
    mountain = Image.open(MOUNTAIN).convert("RGBA")
    mountain = mountain.resize((WIDTH, round(mountain.height * WIDTH / mountain.width)))
    alpha = mountain.getchannel("A").point(lambda a: a * 0.3)
    mountain.putalpha(alpha)
    card.paste(mountain, (0, HEIGHT - mountain.height), mountain)

    draw = ImageDraw.Draw(card)

    # Header: the event on the left, the kind of session on the right.
    draw_text(draw, (MARGIN, MARGIN + 30), "DJANGOCON EUROPE 2027", (ANTON, 38), ACCENT)
    if session.type:
        label = session.type.upper()
        width = text_width(label, LATO_BOLD, 22)
        x1 = WIDTH - MARGIN
        x0 = round(x1 - width - 32)
        pill = _pill((x1 - x0, 40), radius=20, stroke=2)
        card.paste(pill, (x0, MARGIN - 2), pill)
        draw_text(draw, (x0 + 16, MARGIN + 26), label, (LATO_BOLD, 22), ACCENT)

    # The title, as large as it can be in three lines.
    size, lines = fit(session.title, ANTON, WIDTH - 2 * MARGIN, 3, range(76, 39, -4))
    line_height = round(size * 1.18)
    y = MARGIN + 80 + size
    for line in lines:
        draw_text(draw, (MARGIN, y), line, (ANTON, size), PAPER)
        y += line_height

    # Speakers, with their photos when pretalx has them.
    y += 34
    x = MARGIN
    avatars = [
        STATIC / speaker.avatar
        for speaker in session.speakers
        if speaker.avatar and (STATIC / speaker.avatar).exists()
    ]
    for path in avatars[:4]:
        card.paste(photo := _avatar(path, 64), (x, y - 46), photo)
        x += 76
    if avatars:
        x += 8
    names = session.speaker_names
    name_size, name_lines = fit(names, LATO_BOLD, WIDTH - MARGIN - x, 1, range(34, 21, -2))
    draw_text(draw, (x, y), name_lines[0], (LATO_BOLD, name_size), PAPER)

    draw_text(draw, (MARGIN, y + 48), _when(session), (LATO, 26), MUTED)
    domain = "2027.djangocon.eu"
    draw_text(draw, (WIDTH - MARGIN - text_width(domain, LATO_BOLD, 26), HEIGHT - 44), domain, (LATO_BOLD, 26), PAPER)

    out.parent.mkdir(parents=True, exist_ok=True)
    # Lossless PNG. Not WebP: link unfurlers (LinkedIn, X, Slack, Mastodon,
    # iMessage...) are the only ones fetching these, and some still drop a WebP
    # og:image without a word. Not JPEG: its blocking and half-resolution
    # colour smeared the red header and the edges of the title (q80 4:2:0 was
    # visibly soft; even q95 4:4:4 rings and is larger). Not a palette PNG:
    # 64 colours kept the text crisp but posterised the speaker photos. ~170 KB
    # is well inside every unfurler's limit. Pillow writes the same bytes for
    # the same input, so re-running the command only shows up in git for cards
    # whose talk actually changed.
    card.save(out, "PNG", optimize=True)
