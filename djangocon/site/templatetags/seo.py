"""schema.org JSON-LD for search engines.

Built here rather than written out in a template: djLint's formatter treats a
<script> body as JavaScript and mangles any template tag inside it, and
json.dumps gets the escaping right for free.

Every value is repeated from somewhere a visitor can read it, and Google
drops markup that disagrees with the page, so keep them in step:

    dates      content/home/dates.md (main conference + sprints)
    location   content/information/venue/0_venue.md
    low price  the cheapest "from" price in templates/modules/home_tickets.html
    tickets    the Pretix link used across the site

Online tickets are sold too, hence MixedEventAttendanceMode and a
VirtualLocation next to the venue.
"""

import json

from django import template
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from djangocon.site.utils.content import get_navigation

register = template.Library()

SITE = "https://2027.djangocon.eu"
TICKETS_URL = "https://pretix.evolutio.pt/evolutio/djceu27/"

# The nodes the home page defines; every other page points at them by @id.
EVENT_ID = f"{SITE}/#event"
ORGANIZATION_ID = f"{SITE}/#organization"
WEBSITE_ID = f"{SITE}/#website"

LOCATION = [
    {
        "@type": "Place",
        "name": "SoWi University Innsbruck",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "Universitätsstrasse 15",
            "postalCode": "6020",
            "addressLocality": "Innsbruck",
            "addressRegion": "Tyrol",
            "addressCountry": "AT",
        },
        "geo": {"@type": "GeoCoordinates", "latitude": 47.26986, "longitude": 11.398466},
    },
    {"@type": "VirtualLocation", "url": f"{SITE}/"},
]


def home_graph() -> list[dict]:
    """The Event, and the Organization and WebSite it belongs to."""
    organization = ORGANIZATION_ID
    return [
        {
            "@type": "Event",
            "@id": EVENT_ID,
            "name": "DjangoCon Europe 2027",
            "description": (
                "The official Django conference in Europe - run by the community for the community. "
                "Three days of talks and two days of sprints in Innsbruck, Austria."
            ),
            "url": f"{SITE}/",
            "image": SITE + static("images/other/opengraph.jpg"),
            "startDate": "2027-02-17",
            "endDate": "2027-02-21",
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/MixedEventAttendanceMode",
            "inLanguage": "en",
            "location": LOCATION,
            "offers": {
                "@type": "AggregateOffer",
                "url": TICKETS_URL,
                "lowPrice": "79",
                "priceCurrency": "EUR",
                "availability": "https://schema.org/InStock",
            },
            "organizer": {"@id": organization},
        },
        {
            "@type": "Organization",
            "@id": organization,
            "name": "DjangoCon Europe",
            "url": f"{SITE}/",
            "logo": SITE + static("images/favicons/android-chrome-512x512.png"),
            "sameAs": list(get_navigation().get("social_media", {}).values()),
        },
        {
            "@type": "WebSite",
            "@id": WEBSITE_ID,
            "name": "DjangoCon Europe 2027",
            "url": f"{SITE}/",
            "publisher": {"@id": organization},
        },
    ]


def _people(session) -> list[dict]:
    return [{"@type": "Person", "name": speaker.name} for speaker in session.speakers]


def _abstract(session) -> str:
    return " ".join(session.abstract.split()) or session.title


def session_event(session, url: str) -> dict:
    """A scheduled talk as an Event of its own, part of the conference."""
    event = {
        "@type": "Event",
        "@id": f"{url}#session",
        "name": session.title,
        "description": _abstract(session),
        "url": url,
        "image": SITE + static(session.card),
        "startDate": session.start.isoformat(),
        "endDate": session.end.isoformat(),
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/MixedEventAttendanceMode",
        "inLanguage": "en",
        "location": LOCATION,
        "superEvent": {"@id": EVENT_ID},
        "organizer": {"@id": ORGANIZATION_ID},
    }
    if session.speakers:
        event["performer"] = _people(session)
    return event


def video_object(session, url: str) -> dict:
    """A talk's recording, so search engines can list the talk page as a video result.

    uploadDate is the day the talk was given (the date on the page): the
    YouTube upload date is not known here, and Google requires one. The
    thumbnail is YouTube's own, the one the page shows.
    """
    video = {
        "@type": "VideoObject",
        "@id": f"{url}#recording",
        "name": session.title,
        "description": _abstract(session),
        "thumbnailUrl": [f"https://i.ytimg.com/vi/{session.video}/hqdefault.jpg"],
        "embedUrl": f"https://www.youtube-nocookie.com/embed/{session.video}",
        "url": url,
        "inLanguage": "en",
        "recordedAt": {"@id": f"{url}#session" if session.is_scheduled else EVENT_ID},
    }
    if session.is_scheduled:
        video["uploadDate"] = session.start.isoformat()
    # No duration: the slot length is not the video's, and a wrong one is worse than none.
    if session.speakers:
        video["actor"] = _people(session)
    return video


def page_graph(context) -> list[dict]:
    """Every page but the home: a WebPage in the site and its breadcrumb trail.

    A talk page adds the talk as an Event (once it has a time) and its
    recording as a VideoObject (once it has one). The page name and
    description are the ones in the title and meta description tags.
    """
    path = context["request"].path
    url = SITE + path
    name = context["menu"]
    session = context.get("session")
    image = context.get("og_image") or "images/other/opengraph.jpg"

    trail = [("Home", "/")]
    if session:
        trail.append(("Schedule", "/talks/schedule/"))
    trail.append((name, path))

    page = {
        "@type": "WebPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": f"{name} - DjangoCon Europe 2027",
        "description": context.get("description") or context.get("site_description", ""),
        "inLanguage": "en",
        "isPartOf": {"@id": WEBSITE_ID},
        "about": {"@id": EVENT_ID},
        "primaryImageOfPage": SITE + static(image),
        "breadcrumb": {"@id": f"{url}#breadcrumb"},
    }
    graph = [
        page,
        {
            "@type": "BreadcrumbList",
            "@id": f"{url}#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": position, "name": label, "item": SITE + href}
                for position, (label, href) in enumerate(trail, start=1)
            ],
        },
    ]
    if session and session.is_scheduled:
        graph.append(session_event(session, url))
        page["mainEntity"] = {"@id": f"{url}#session"}
    if session and session.video:
        graph.append(video_object(session, url))
        page["video"] = {"@id": f"{url}#recording"}
    return graph


def _script(data: dict) -> str:
    text = json.dumps({"@context": "https://schema.org", **data}, ensure_ascii=False)
    # "</" would close the <script> early; "<\/" means the same thing in JSON.
    return format_html('<script type="application/ld+json">{}</script>', mark_safe(text.replace("</", "<\\/")))  # noqa: S308


@register.simple_tag
def home_json_ld():
    """``<script type="application/ld+json">`` for the home page."""
    return _script({"@graph": home_graph()})


@register.simple_tag(takes_context=True)
def page_json_ld(context):
    """``<script type="application/ld+json">`` for every other page (base.html).

    Error pages render without a ``menu`` and get none: there is no page there
    to describe.
    """
    if not context.get("menu") or "request" not in context:
        return ""
    return _script({"@graph": page_graph(context)})
