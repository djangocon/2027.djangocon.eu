"""
Base settings to build other settings files upon.
"""

from pathlib import Path

import environ
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve(strict=True).parent.parent.parent
APPS_DIR = BASE_DIR / "djangocon"
env = environ.Env()

READ_DOT_ENV_FILE = env.bool("DJANGO_READ_DOT_ENV_FILE", default=True)
if READ_DOT_ENV_FILE:
    env.read_env(str(BASE_DIR / ".env"))

DEBUG = env.bool("DJANGO_DEBUG", False)
TIME_ZONE = "Europe/Vienna"
LANGUAGE_CODE = "en"
USE_I18N = False
USE_TZ = True

CONTENT_DIR = APPS_DIR / "content"

PRETALX_EVENT_URL = "https://pretalx.evolutio.pt/djangocon-europe-2027/"

GA4_MEASUREMENT_ID = env("DJANGO_GA4_MEASUREMENT_ID", default="")
PRETIX_HOST = env("DJANGO_PRETIX_HOST", default="pretix.evolutio.pt")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DJANGO_APPS = [
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
]
THIRD_PARTY_APPS = []
LOCAL_APPS = [
    "djangocon.site",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "djangocon.site.security_headers.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.http.ConditionalGetMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

STATIC_ROOT = str(BASE_DIR / "staticfiles")
STATIC_URL = "/static/"
STATICFILES_DIRS = [str(APPS_DIR / "static")]
STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [str(APPS_DIR / "templates")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.template.context_processors.static",
                "djangocon.site.utils.context_processors.links",
                "djangocon.site.utils.context_processors.analytics",
                "djangocon.site.utils.context_processors.event_clock",
            ],
        },
    }
]

X_FRAME_OPTIONS = "DENY"
SILENCED_SYSTEM_CHECKS = ["security.W003"]

# The Content-Security-Policy, sent by Django's ContentSecurityPolicyMiddleware.
# No inline script or style is allowed. The outside hosts are Google Analytics
# (loaded only after consent), the YouTube player and thumbnails on talk pages,
# and the OpenStreetMap embed on the venue page.
GOOGLE_ANALYTICS_HOSTS = [
    "https://*.google-analytics.com",
    "https://*.analytics.google.com",
    "https://*.googletagmanager.com",
]
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, "https://www.googletagmanager.com"],
    "style-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:", "blob:", "https://i.ytimg.com", *GOOGLE_ANALYTICS_HOSTS],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF, *GOOGLE_ANALYTICS_HOSTS],
    "media-src": [CSP.SELF],
    "frame-src": ["https://www.youtube-nocookie.com", "https://www.openstreetmap.org"],
    "worker-src": [CSP.SELF],
    "manifest-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"verbose": {"format": "%(levelname)s %(asctime)s %(module)s %(process)d %(thread)d %(message)s"}},
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        }
    },
    "root": {"level": "INFO", "handlers": ["console"]},
}
