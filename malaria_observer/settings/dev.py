from .base import *
from .logging_config import LOGGING

# Enforced here, so problems show up in development.
SECURE_CSP = SITE_CSP

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

LOGGING = LOGGING.copy()
LOGGING["root"] = LOGGING["root"].copy()
LOGGING["root"]["handlers"] = ["console"]
LOGGING["root"]["level"] = "DEBUG"

STORAGES["staticfiles"]["BACKEND"] = (
    "django.contrib.staticfiles.storage.StaticFilesStorage"
)

try:
    from .local import *
except ImportError:
    pass
