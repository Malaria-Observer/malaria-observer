from .base import *
from .logging_config import LOGGING
from .sentry import init_sentry

DEBUG = False

# Only accept requests forwarded by the Cloudflare Worker (see base.py).
REQUIRE_ORIGIN_SECRET = True

WAGTAILADMIN_BASE_URL = "https://staging.malaria.observer"

# The Cloudflare Worker sends X-Forwarded-Proto: https (see
# SECURE_PROXY_SSL_HEADER in base.py), so requests it forwards count as
# secure and the redirect can't loop.
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# One year, for this host only. No includeSubDomains or preload yet: not every
# subdomain is confirmed to be HTTPS-only, and a preload entry is very hard to
# undo. Revisit once that is settled.
SECURE_HSTS_SECONDS = 31536000
SILENCED_SYSTEM_CHECKS = [
    "security.W005",  # HSTS without includeSubDomains, deliberately (see above)
    "security.W021",  # HSTS without preload, deliberately (see above)
]

# Build new dicts rather than editing base's in place, so importing this
# module can't change the storage settings of anything else that shares them.
STORAGES = {
    **STORAGES,
    # ManifestStaticFilesStorage is recommended in production, to prevent
    # outdated JavaScript / CSS assets being served from cache
    # (e.g. after a Wagtail upgrade).
    # See https://docs.djangoproject.com/en/6.0/ref/contrib/staticfiles/#manifeststaticfilesstorage
    "staticfiles": {
        **STORAGES["staticfiles"],
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
    "default": {
        "BACKEND": "storages.backends.gcloud.GoogleCloudStorage",
        "OPTIONS": {
            "bucket_name": env("GS_BUCKET_NAME"),
            "project_id": env("GS_PROJECT_ID"),
            "querystring_auth": False,
            "location": "media",
            "file_overwrite": False,
        },
    },
}

MEDIA_URL = f"https://storage.googleapis.com/{env('GS_BUCKET_NAME')}/media/"

GS_FILE_OVERWRITE = False

# Report only, with no reporting endpoint: violations show in the browser
# console, and a later change will enforce the policy. Images from the media
# bucket are allowed by path (a source ending in "/" matches only that prefix),
# not by the whole storage.googleapis.com host. This is a new dict, so base's
# SITE_CSP isn't changed.
SECURE_CSP_REPORT_ONLY = {
    **SITE_CSP,
    "img-src": [
        *SITE_CSP["img-src"],
        f"https://storage.googleapis.com/{env('GS_BUCKET_NAME')}/",
    ],
}

SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    init_sentry(dsn=SENTRY_DSN, environment=ENVIRONMENT)

LOGGING = LOGGING.copy()
LOGGING["root"] = LOGGING["root"].copy()
LOGGING["root"]["handlers"] = ["json"]
LOGGING["root"]["level"] = "INFO"

try:
    from .local import *
except ImportError:
    pass
