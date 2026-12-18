"""QR codes, drawn as SVG in the page itself.

The signage screen shows them. The Content-Security-Policy allows no image
from another host, so they cannot come from a QR service; drawing them here
also means they need no JavaScript and work on a screen that has lost its
connection. segno does the encoding; the squares are joined into one path, a
rectangle per run of dark modules, which keeps the markup short.
"""

from functools import lru_cache
from itertools import groupby

import segno
from django.utils.html import format_html
from django.utils.safestring import SafeString

QUIET_ZONE = 4


@lru_cache(maxsize=64)
def svg(text: str, label: str) -> SafeString:
    """``text`` as a QR code: black on white with the quiet zone a scanner needs, sized by CSS."""
    matrix = segno.make(text, error="m", micro=False).matrix
    size = len(matrix) + 2 * QUIET_ZONE
    runs = []
    for y, row in enumerate(matrix, start=QUIET_ZONE):
        x = QUIET_ZONE
        for dark, modules in groupby(row, key=bool):
            length = len(tuple(modules))
            if dark:
                runs.append(f"M{x} {y}h{length}v1h-{length}z")
            x += length
    return format_html(
        '<svg class="qr" viewBox="0 0 {size} {size}" role="img" aria-label="{label}" shape-rendering="crispEdges">'
        '<path fill="#fff" d="M0 0h{size}v{size}h-{size}z"/><path fill="#000" d="{path}"/></svg>',
        size=size,
        label=label,
        path="".join(runs),
    )
