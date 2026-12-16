from django.conf import settings
from django.contrib.sitemaps.views import sitemap
from django.urls import path
from django.urls import re_path
from django.views import defaults as default_views
from django.views.generic import RedirectView

from djangocon.site import views
from djangocon.site.security_headers import csp_report
from djangocon.site.sitemaps import SITEMAPS

urlpatterns = [
    path("", views.home, name="home"),
    # SEO. Both live at the root because that is the only place crawlers look
    # for them: robots.txt is only read at /robots.txt, and a sitemap outside
    # the root can only cover URLs below its own path.
    path("robots.txt", views.robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="django.contrib.sitemaps.views.sitemap"),
    # https://llmstxt.org/ -- also only looked for at the root.
    path("llms.txt", views.llms_txt, name="llms_txt"),
    # Legacy URL for the home page (linked from older material); one canonical URL is better for SEO.
    path("home/", RedirectView.as_view(url="/", permanent=True)),
    path("sponsors/sponsors/", views.sponsors, name="sponsors"),
    # Short link to the Discord invite; must come before the <slug:menu>/ catch-all.
    path("discord/", views.discord, name="discord"),
    # The service worker has to sit at the root to be allowed to control every page.
    path("sw.js", views.service_worker, name="service_worker"),
    # The programme as a calendar, and one page per session (pretalx codes are
    # upper case, so they cannot collide with the lower-case content slugs).
    path("talks/schedule.ics", views.schedule_ics, name="schedule_ics"),
    re_path(r"^talks/(?P<code>[A-Z0-9]{4,10})/$", views.talk, name="talk"),
    path("<slug:menu>/", views.page, name="page"),
    path("<slug:menu>/<slug:submenu>/", views.page, name="subpage"),
]

if settings.DEBUG:
    # This allows the error pages to be debugged during development, just visit
    # these url in browser to see how these error pages look like.
    urlpatterns += [
        path("400/", default_views.bad_request, kwargs={"exception": Exception("Bad Request!")}),
        path("403/", default_views.permission_denied, kwargs={"exception": Exception("Permission Denied")}),
        path("404/", default_views.page_not_found, kwargs={"exception": Exception("Page not Found")}),
        path("500/", default_views.server_error),
    ]
    urlpatterns.insert(0, path("csp-report/", csp_report))
