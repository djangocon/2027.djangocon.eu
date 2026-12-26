import datetime as dt
import hashlib
import json

from django.conf import settings
from django.http import Http404
from django.http import HttpResponse
from django.shortcuts import redirect
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_safe

from djangocon.site.templatetags.seo import event_description
from djangocon.site.utils import ics
from djangocon.site.utils import screen as screen_data
from djangocon.site.utils.content import content_dir
from djangocon.site.utils.content import content_edit_url
from djangocon.site.utils.content import get_navigation
from djangocon.site.utils.content import get_sponsors
from djangocon.site.utils.content import page_description
from djangocon.site.utils.content import page_files
from djangocon.site.utils.content import render_markdown_file
from djangocon.site.utils.content import template_edit_url
from djangocon.site.utils.content import truncate
from djangocon.site.utils.context_processors import request_now
from djangocon.site.utils.event import get_event
from djangocon.site.utils.schedule import Schedule
from djangocon.site.utils.schedule import Session
from djangocon.site.utils.schedule import doors_open
from djangocon.site.utils.schedule import event_day
from djangocon.site.utils.schedule import get_schedule


def _title(path: str, slug: str) -> str:
    """The page's name, taken from its menu label.

    Title-casing the URL slug produced "Cfp", "Tshirts" and "Code Of Conduct",
    and could not know that /information/social_events/ is called "Party". The
    navigation is where a page's name is actually decided, so read it there and
    fall back to the slug only for pages that are not in the menu.
    """
    for item in get_navigation().get("site_menu", {}).values():
        for label, href in item.get("submenu", {}).items():
            if href == path:
                return label
    return slug.replace("_", " ").title()


@require_safe
def home(request):
    directory = content_dir() / "home"
    files = page_files(directory)
    now, _ = request_now(request)
    schedule = get_schedule()
    return render(
        request,
        "pages/home.html",
        {
            "menu": "Home",
            "files": files,
            "edit_url": content_edit_url(directory, files),
            "sponsors": get_sponsors(),
            "hero": render_markdown_file(files["hero"])["meta"] if "hero" in files else {},
            "companion": render_markdown_file(files["companion"])["meta"] if "companion" in files else {},
            "event_day": event_day(now),
            "doors_open": doors_open(),
            "days_to_go": max(0, (doors_open() - now).days),
            "featured": featured_today(schedule, timezone.localdate(now)),
            "schedule": schedule,
        },
    )


HOME_FEATURED = 6


def featured_today(schedule: Schedule, today: dt.date) -> list[Session]:
    """A handful of sessions for the home page, a different handful each day.

    Seeded by the date rather than random per request, so the page stays the
    same all day (and cacheable) while a returning visitor still sees new
    talks. Sessions with a speaker photo go first: a row of faces says
    "people" in a way a row of titles does not.
    """

    def order(session: Session):
        digest = hashlib.sha256(f"{today.isoformat()}:{session.code}".encode()).hexdigest()
        return (not any(speaker.avatar for speaker in session.speakers), digest)

    return sorted(schedule.sessions, key=order)[:HOME_FEATURED]


@require_safe
def talk(request, code):
    """One session: abstract, speakers, time and room, and a share card of its own."""
    schedule = get_schedule()
    session = schedule.get(code)
    if session is None:
        raise Http404
    event = get_event()
    return render(
        request,
        "pages/talk.html",
        {
            "menu": session.title,
            "own_h1": True,
            "edit_url": template_edit_url("pages/talk.html"),
            "session": session,
            "schedule": schedule,
            "description": truncate(" ".join(session.abstract.split())) or session.speaker_names,
            "og_image": session.card,
            "og_image_type": "image/png",
            "og_image_alt": f"{session.title}, by {session.speaker_names}, at {event.name}",
            "share_url": f"{event.site}{request.path}",
            "share_text": f"“{session.title}” at #DjangoConEurope {event.year} in {event.venue.city}",
        },
    )


@require_safe
def speaker(request, slug):
    """One speaker: who they are and what they are giving, at an address of their own.

    The picture a link to the page unfurls with is the share card of their
    first session, which has their name and face on it.
    """
    schedule = get_schedule()
    profile = schedule.profile(slug)
    if profile is None:
        raise Http404
    event = get_event()
    person = profile.speaker
    titles = ", ".join(f"“{session.title}”" for session in profile.sessions)
    about = f"{person.name} is giving {titles} at {event.name}. {' '.join(person.biography.split())}"
    first = profile.sessions[0]
    return render(
        request,
        "pages/speaker.html",
        {
            "menu": person.name,
            "own_h1": True,
            "edit_url": template_edit_url("pages/speaker.html"),
            "profile": profile,
            "schedule": schedule,
            "description": truncate(about.strip()),
            "og_image": first.card,
            "og_image_type": "image/png",
            "og_image_alt": f"{first.title}, by {first.speaker_names}, at {event.name}",
            "share_url": f"{event.site}{request.path}",
            "share_text": f"{person.name} is speaking at #DjangoConEurope {event.year} in {event.venue.city}",
        },
    )


@require_safe
def schedule_ics(request):
    """The programme as a calendar: all of it, or ``?talks=CODE,CODE`` for one person's picks.

    The picks live in the visitor's browser (localStorage), so the codes ride
    in the URL; subscribing to that URL keeps their calendar in step with room
    and time changes. Unknown codes are dropped rather than rejected: a talk
    may have been withdrawn since the link was made.

    The whole programme also carries what is not a session but is worth a
    calendar entry (registration, lightning talks, the sprints); a person's
    picks are only what they picked.
    """
    schedule = get_schedule()
    sessions = schedule.scheduled
    extras = schedule.calendar_extras
    picked = [code for code in request.GET.get("talks", "").split(",") if code]
    filename = slugify(get_event().name)
    name = get_event().name
    if picked:
        wanted = set(picked)
        sessions = [session for session in sessions if session.code in wanted]
        extras = ()
        name = f"My {name}"
    response = HttpResponse(
        ics.calendar(sessions, name=name, stamp=timezone.now(), extras=extras),
        content_type="text/calendar; charset=utf-8",
    )
    response["Content-Disposition"] = f'inline; filename="{filename}.ics"'
    return response


@require_safe
def screen(request):
    """/screen/, for a TV at the venue: what is on now and next in each room, and a few things to know.

    ``?room=main-hall`` keeps one room, for a screen at its door, and
    ``?theme=light`` suits a bright room; the icon in the page's corner lists
    both. The page is not linked from anywhere and asks not to be indexed: it
    is of no use on a phone. The Wi-Fi, the Code of Conduct contact and the
    lightning talk sign-up link are the ones the installed app shows, from
    content/home/companion.md.
    """
    schedule = get_schedule()
    rooms = schedule.rooms
    options = screen_data.options(request.path, request.GET, rooms, preview=settings.DEBUG)
    wanted = request.GET.get("room", "")
    if wanted:
        rooms = tuple(room for room in rooms if slugify(room) == slugify(wanted))
        if not rooms:
            raise Http404
    files = page_files(content_dir() / "home")
    response = render(
        request,
        "pages/screen.html",
        {
            "rooms": rooms,
            "theme": screen_data.theme(request.GET),
            "options": options,
            "rows": screen_data.rows(schedule, rooms),
            "sponsor_slides": screen_data.sponsor_slides(get_sponsors()),
            "onsite": render_markdown_file(files["companion"])["meta"] if "companion" in files else {},
            "schedule_url": get_event().site + reverse("subpage", args=["talks", "schedule"]),
            "time_zone": settings.TIME_ZONE,
        },
    )
    response["X-Robots-Tag"] = "noindex"
    return response


@require_safe
def service_worker(request):
    """/sw.js, the offline support. It must be served from the root to control every page.

    Its cache name carries the hashed URLs of the stylesheet and script, so a
    deploy that changes either installs a fresh cache and drops the old one.
    """
    assets = [static("css/project.min.css"), static("js/project.min.js"), static("js/vendors.min.js")]
    version = hashlib.sha256("".join(assets).encode()).hexdigest()[:12]
    response = render(
        request,
        "sw.js",
        {
            "version": version,
            "assets": json.dumps(assets),
            "pages": json.dumps(["/", reverse("subpage", args=["talks", "schedule"])]),
        },
        content_type="text/javascript; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache"
    return response


@require_safe
def page(request, menu, submenu=None):
    """A content page: every ``.md`` under ``content/<menu>/[<submenu>/]`` becomes a section.

    A section that needs more than its own text (the speakers, the sponsors)
    names a layout, and the layout fetches the rest with a template tag.
    """
    directory = content_dir() / menu / submenu if submenu else content_dir() / menu
    files = page_files(directory)
    if not files:
        raise Http404
    return render(
        request,
        "pages/default.html",
        {
            "menu": _title(request.path, submenu or menu),
            "files": files,
            "description": page_description(files),
            "edit_url": content_edit_url(directory, files),
        },
    )


@require_safe
def discord(request):
    """/discord/, a short link to the Discord invite for slides, posters and badges.

    Temporary (302) on purpose: invites get replaced, and a permanent redirect
    would stay cached in browsers pointing at the old one. The target is read
    from navigation.json, so changing the invite there updates this too.
    """
    return redirect(get_navigation()["social_media"]["discord"])


@require_safe
def llms_txt(request):
    """/llms.txt (https://llmstxt.org/): the site summarised for language models.

    Built from the same sources as the pages so it never drifts: the menu in
    navigation.json gives the sections and page names, each page's meta
    description the one-line summary, and event.json the dates and venue.
    """
    sections = []
    for group, item in get_navigation().get("site_menu", {}).items():
        links = []
        for label, href in item.get("submenu", {}).items():
            parts = [part for part in href.split("/") if part]
            files = page_files(content_dir().joinpath(*parts)) if parts else {}
            if not files:
                continue
            links.append(
                {
                    "title": label,
                    "url": request.build_absolute_uri(href),
                    "description": page_description(files),
                }
            )
        if links:
            sections.append({"title": group.replace("/", " & "), "links": links})
    return render(
        request,
        "llms.txt",
        {
            "summary": event_description(),
            "home_url": request.build_absolute_uri("/"),
            "sitemap_url": request.build_absolute_uri(reverse("django.contrib.sitemaps.views.sitemap")),
            "sections": sections,
        },
        content_type="text/plain; charset=utf-8",
    )


@require_safe
def robots_txt(request):
    """/robots.txt, pointing crawlers at the sitemap.

    The sitemap URL has to be absolute -- a relative one is ignored -- and is
    built from the request so it stays right on any host the site is served
    from, rather than hardcoding the production domain into a file that also
    gets served in development.
    """
    sitemap_url = request.build_absolute_uri(reverse("django.contrib.sitemaps.views.sitemap"))
    return render(request, "robots.txt", {"sitemap_url": sitemap_url}, content_type="text/plain")
