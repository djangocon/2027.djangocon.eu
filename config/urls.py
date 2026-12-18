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
    path("robots.txt", views.robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="django.contrib.sitemaps.views.sitemap"),
    path("llms.txt", views.llms_txt, name="llms_txt"),
    path("home/", RedirectView.as_view(url="/", permanent=True)),
    path("discord/", views.discord, name="discord"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("screen/", views.screen, name="screen"),
    path("talks/schedule.ics", views.schedule_ics, name="schedule_ics"),
    re_path(r"^talks/(?P<code>[A-Z0-9]{4,10})/$", views.talk, name="talk"),
    path("talks/speakers/<slug:slug>/", views.speaker, name="speaker"),
    path("<slug:menu>/", views.page, name="page"),
    path("<slug:menu>/<slug:submenu>/", views.page, name="subpage"),
]

if settings.DEBUG:
    urlpatterns += [
        path("400/", default_views.bad_request, kwargs={"exception": Exception("Bad Request!")}),
        path("403/", default_views.permission_denied, kwargs={"exception": Exception("Permission Denied")}),
        path("404/", default_views.page_not_found, kwargs={"exception": Exception("Page not Found")}),
        path("500/", default_views.server_error),
    ]
    urlpatterns.insert(0, path("csp-report/", csp_report))
