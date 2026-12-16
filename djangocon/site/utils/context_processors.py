import datetime as dt

from django.conf import settings
from django.utils import timezone

from djangocon.site.utils.content import get_navigation
from djangocon.site.utils.schedule import event_phase
from djangocon.site.utils.version import deployed_commit

SITE_DESCRIPTION = (
    "The official Django conference in Europe - run by the community for the community. "
    "Innsbruck, Austria, 17-21 February 2027."
)


def links(request):
    """Expose the nav and social links from content/navigation.json to every template.

    The site-wide description rides along: it is the fallback for pages that do
    not pass their own, and error pages render without a view's context. So
    does the deployed commit, which the footer shows.
    """
    return {**get_navigation(), "site_description": SITE_DESCRIPTION, "deployed_commit": deployed_commit()}


def analytics(request):
    """Expose the GA4 settings so base.html can decide whether to load the tag.

    The Pretix host travels with the measurement ID because the only thing that
    reads it is the ticket-link click tracker inside the same tag module.
    """
    return {
        "ga4_measurement_id": settings.GA4_MEASUREMENT_ID,
        "pretix_host": settings.PRETIX_HOST,
    }


# Set by the debug bar (modules/debug_bar.html), so a chosen moment holds
# while clicking around the site instead of only for one ?now= URL.
PREVIEW_NOW_COOKIE = "preview_now"


def request_now(request) -> tuple[dt.datetime, bool]:
    """The time to render the page at, and whether it was overridden.

    With DEBUG on, ``?now=2027-02-17T10:30`` renders any page as it will look
    at that moment (Innsbruck time) -- the only way to check the conference-
    week home page and the "on now" markers before February. Without ?now=,
    the debug bar's cookie does the same for every page. project.js reads the
    moment from <html data-now> and keeps its clock running from there.
    """
    override = ""
    if settings.DEBUG:
        override = request.GET.get("now") or request.COOKIES.get(PREVIEW_NOW_COOKIE, "")
    if override:
        try:
            moment = dt.datetime.fromisoformat(override)
        except ValueError:
            pass
        else:
            return (timezone.make_aware(moment) if timezone.is_naive(moment) else moment), True
    return timezone.now(), False


def event_clock(request):
    """Where we are in the conference ("before", "during", "after"), for every template."""
    now, overridden = request_now(request)
    return {
        "event_now": now,
        "event_now_override": now.isoformat() if overridden else "",
        "event_phase": event_phase(now),
        # Only with hashed static names (production) can the worker cache
        # assets safely; in development it would pin stale CSS and JS.
        "offline_support": not settings.DEBUG,
        # DEBUG only: the debug bar, and ?standalone=1 to preview the
        # installed-app layout in a tab. Never on in production, where the
        # preview_now cookie is ignored too (request_now).
        "preview_tools": settings.DEBUG,
        "preview_now_cookie": PREVIEW_NOW_COOKIE,
    }
