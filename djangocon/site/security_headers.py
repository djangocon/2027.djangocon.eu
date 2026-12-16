"""Content-Security-Policy, Permissions-Policy and Cross-Origin-Resource-Policy.

The CSP allows no inline script or style. The outside hosts are Google
Analytics (loaded only after consent), the YouTube player and thumbnails on
talk pages, and the OpenStreetMap embed on the venue page. With DEBUG on it is
Report-Only, because browser-sync injects an inline script, and violations go
to /csp-report/, which logs them.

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

GOOGLE_ANALYTICS = (
    "https://*.google-analytics.com",
    "https://*.analytics.google.com",
    "https://*.googletagmanager.com",
)
YOUTUBE = "https://www.youtube-nocookie.com"

POLICY = {
    "default-src": ("'self'",),
    "script-src": ("'self'", "https://www.googletagmanager.com"),
    "style-src": ("'self'",),
    "img-src": ("'self'", "data:", "blob:", "https://i.ytimg.com", *GOOGLE_ANALYTICS),
    "font-src": ("'self'",),
    "connect-src": ("'self'", *GOOGLE_ANALYTICS),
    "media-src": ("'self'",),
    "frame-src": (YOUTUBE, "https://www.openstreetmap.org"),
    "worker-src": ("'self'",),
    "manifest-src": ("'self'",),
    "object-src": ("'none'",),
    "base-uri": ("'self'",),
    "form-action": ("'self'",),
    "frame-ancestors": ("'none'",),
}

PERMISSIONS = {
    "accelerometer": (),
    "browsing-topics": (),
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


def csp_value(policy: dict[str, tuple[str, ...]] = POLICY, report_uri: str = "") -> str:
    directives = [f"{name} {' '.join(sources)}" for name, sources in policy.items()]
    if report_uri:
        directives.append(f"report-uri {report_uri}")
    return "; ".join(directives)


def permissions_value(permissions: dict[str, tuple[str, ...]] = PERMISSIONS) -> str:
    def allow(origins):
        return " ".join(origin if origin == "self" else f'"{origin}"' for origin in origins)

    return ", ".join(f"{feature}=({allow(origins)})" for feature, origins in permissions.items())


class SecurityHeadersMiddleware:
    """Static files may be embedded anywhere (share cards, logos); everything else only here."""

    def __init__(self, get_response):
        self.get_response = get_response
        if settings.DEBUG:
            self.csp = ("Content-Security-Policy-Report-Only", csp_value(report_uri="/csp-report/"))
        else:
            self.csp = ("Content-Security-Policy", csp_value())
        self.permissions = permissions_value()

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(*self.csp)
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
