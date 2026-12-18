"""``{% qr_code url "what it leads to" %}`` (see utils/qr.py)."""

from django import template
from django.utils.safestring import SafeString

from djangocon.site.utils import qr

register = template.Library()


@register.simple_tag
def qr_code(text: str, label: str = "") -> SafeString:
    return qr.svg(text, label or f"QR code for {text}")
