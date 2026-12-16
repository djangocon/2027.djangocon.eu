import os

from django.core.management.utils import get_random_secret_key

from .base import *

DEBUG = True
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()
ALLOWED_HOSTS = ["*"]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "",
    }
}

INSTALLED_APPS = ["whitenoise.runserver_nostatic", *INSTALLED_APPS]

X_FRAME_OPTIONS = "SAMEORIGIN"
