"""Permissions-Policy and Cross-Origin-Resource-Policy, and where CSP reports go.

The Content-Security-Policy itself is Django's: the policy is `SECURE_CSP` in
config/settings/base.py and `ContentSecurityPolicyMiddleware` sends it. With
the local settings it is Report-Only and violations go to /csp-report/, which
logs them; Django has no endpoint of its own for that.

There is no Cross-Origin-Embedder-Policy: it would block the YouTube and
OpenStreetMap iframes, and the site uses nothing that needs cross-origin
isolation.
"""

import json
import logging

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)

YOUTUBE = "https://www.youtube-nocookie.com"

PERMISSIONS = {
    "accelerometer": (),
    "camera": (),
    "geolocation": (),
    "gyroscope": (),
    "magnetometer": (),
    "microphone": (),
    "payment": (),
    "usb": (),
    "autoplay": ("self", YOUTUBE),
    "encrypted-media": ("self", YOUTUBE),
    "fullscreen": ("self", YOUTUBE),
    "picture-in-picture": ("self", YOUTUBE),
    "web-share": ("self",),
}


def permissions_value(permissions: dict[str, tuple[str, ...]] = PERMISSIONS) -> str:
    def allow(origins):
        return " ".join(origin if origin == "self" else f'"{origin}"' for origin in origins)

    return ", ".join(f"{feature}=({allow(origins)})" for feature, origins in permissions.items())


class SecurityHeadersMiddleware:
    """Static files may be embedded anywhere (share cards, logos); everything else only here."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.permissions = permissions_value()

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Permissions-Policy", self.permissions)
        static = request.path.startswith(settings.STATIC_URL)
        response.setdefault("Cross-Origin-Resource-Policy", "cross-origin" if static else "same-origin")
        return response


@csrf_exempt
@require_POST
def csp_report(request):
    """DEBUG only (config/urls.py): log what the policy would have blocked."""
    try:
        report = json.loads(request.body).get("csp-report", {})
    except ValueError:
        report = {}
    logger.warning(
        "CSP violation on %s: %s blocked %s",
        report.get("document-uri"),
        report.get("violated-directive"),
        report.get("blocked-uri"),
    )
    return HttpResponse(status=204)
