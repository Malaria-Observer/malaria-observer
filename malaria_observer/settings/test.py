from .base import *

DEBUG = False

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# Enforced here, so the tests catch anything the policy would block.
SECURE_CSP = SITE_CSP

ALLOWED_HOSTS = ["testserver", "localhost"]

SECRET_KEY = "test-secret-key"

STORAGES["staticfiles"]["BACKEND"] = (
    "django.contrib.staticfiles.storage.StaticFilesStorage"
)
