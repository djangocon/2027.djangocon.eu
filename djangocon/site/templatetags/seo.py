"""schema.org JSON-LD for search engines.

Built here rather than written out in a template: djLint's formatter treats a
<script> body as JavaScript and mangles any template tag inside it, and
json.dumps gets the escaping right for free.

Every value is repeated from somewhere a visitor can read it, and Google
drops markup that disagrees with the page. The name, dates, venue, ticket
link and lowest price all come from content/event.json, which the pages read
too; the dates and the venue are also written out in content/home/dates.md
and content/information/venue/0_venue.md, so keep those in step.

Online tickets are sold too, hence MixedEventAttendanceMode and a
VirtualLocation next to the venue.
"""

import json

from django import template
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from djangocon.site.utils.content import get_navigation
from djangocon.site.utils.event import get_event
from djangocon.site.utils.schedule import get_schedule

register = template.Library()


def _site() -> str:
    return get_event().site


def event_id() -> str:
    return f"{_site()}/#event"


def organization_id() -> str:
    return f"{_site()}/#organization"


def website_id() -> str:
    return f"{_site()}/#website"


def event_description() -> str:
    venue = get_event().venue
    return (
        "The official Django conference in Europe - run by the community for the community. "
        f"Three days of talks and two days of sprints in {venue.city}, {venue.country}."
    )


def location() -> list[dict]:
    venue = get_event().venue
    return [
        {
            "@type": "Place",
            "name": venue.name,
            "address": {
                "@type": "PostalAddress",
                "streetAddress": venue.street,
                "postalCode": venue.postal_code,
                "addressLocality": venue.city,
                "addressRegion": venue.region,
                "addressCountry": venue.country_code,
            },
            "geo": {"@type": "GeoCoordinates", "latitude": venue.latitude, "longitude": venue.longitude},
        },
        {"@type": "VirtualLocation", "url": f"{_site()}/"},
    ]


def home_graph() -> list[dict]:
    """The Event, and the Organization and WebSite it belongs to."""
    event = get_event()
    site = event.site
    organization = organization_id()
    return [
        {
            "@type": "Event",
            "@id": event_id(),
            "name": event.name,
            "description": event_description(),
            "url": f"{site}/",
            "image": site + static("images/other/opengraph.jpg"),
            "startDate": event.start.isoformat(),
            "endDate": event.end.isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/MixedEventAttendanceMode",
            "inLanguage": "en",
            "location": location(),
            "offers": {
                "@type": "AggregateOffer",
                "url": event.tickets_url,
                "lowPrice": str(event.low_price),
                "priceCurrency": "EUR",
                "availability": "https://schema.org/InStock",
            },
            "organizer": {"@id": organization},
        },
        {
            "@type": "Organization",
            "@id": organization,
            "name": "DjangoCon Europe",
            "url": f"{site}/",
            "logo": site + static("images/favicons/android-chrome-512x512.png"),
            "sameAs": list(get_navigation().get("social_media", {}).values()),
        },
        {
            "@type": "WebSite",
            "@id": website_id(),
            "name": event.name,
            "url": f"{site}/",
            "publisher": {"@id": organization},
        },
    ]


def _person(speaker) -> dict:
    """A speaker, pointing at their page on this site when they have one."""
    person = {"@type": "Person", "name": speaker.name}
    slug = get_schedule().slug_of(speaker)
    if slug:
        url = _site() + reverse("speaker", args=[slug])
        person |= {"@id": f"{url}#person", "url": url}
    return person


def _people(session) -> list[dict]:
    return [_person(speaker) for speaker in session.speakers]


def profile_person(profile, url: str) -> dict:
    """The speaker a speaker page is about, with the scheduled sessions they give."""
    speaker = profile.speaker
    person = _person(speaker)
    if speaker.biography:
        person["description"] = " ".join(speaker.biography.split())
    if speaker.avatar:
        person["image"] = _site() + static(speaker.avatar)
    giving = [
        {"@id": f"{_site()}{reverse('talk', args=[session.code])}#session"}
        for session in profile.sessions
        if session.is_scheduled
    ]
    if giving:
        person["performerIn"] = giving
    return person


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
        "image": _site() + static(session.card),
        "startDate": session.start.isoformat(),
        "endDate": session.end.isoformat(),
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/MixedEventAttendanceMode",
        "inLanguage": "en",
        "location": location(),
        "superEvent": {"@id": event_id()},
        "organizer": {"@id": organization_id()},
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
        "recordedAt": {"@id": f"{url}#session" if session.is_scheduled else event_id()},
    }
    if session.is_scheduled:
        video["uploadDate"] = session.start.isoformat()
    if session.speakers:
        video["actor"] = _people(session)
    return video


def page_graph(context) -> list[dict]:
    """Every page but the home: a WebPage in the site and its breadcrumb trail.

    A talk page adds the talk as an Event (once it has a time) and its
    recording as a VideoObject (once it has one). A speaker page is a
    ProfilePage about a Person, who performs in their scheduled talks. The
    page name and description are the ones in the title and meta description
    tags.
    """
    path = context["request"].path
    site = _site()
    url = site + path
    name = context["menu"]
    session = context.get("session")
    profile = context.get("profile")
    image = context.get("og_image") or "images/other/opengraph.jpg"

    trail = [("Home", "/")]
    if session:
        trail.append(("Schedule", "/talks/schedule/"))
    if profile:
        trail.append(("Speakers", "/talks/speakers/"))
    trail.append((name, path))

    page = {
        "@type": "WebPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": f"{name} - {get_event().name}",
        "description": context.get("description") or context.get("site_description", ""),
        "inLanguage": "en",
        "isPartOf": {"@id": website_id()},
        "about": {"@id": event_id()},
        "primaryImageOfPage": site + static(image),
        "breadcrumb": {"@id": f"{url}#breadcrumb"},
    }
    graph = [
        page,
        {
            "@type": "BreadcrumbList",
            "@id": f"{url}#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": position, "name": label, "item": site + href}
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
    if profile:
        graph.append(profile_person(profile, url))
        page["@type"] = "ProfilePage"
        page["mainEntity"] = {"@id": f"{url}#person"}
    return graph


def _script(data: dict) -> str:
    text = json.dumps({"@context": "https://schema.org", **data}, ensure_ascii=False)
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
