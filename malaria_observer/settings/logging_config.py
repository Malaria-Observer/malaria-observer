import copy
from typing import Any, Dict

LOGGING: Dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "malaria_observer.log_format.CloudLoggingFormatter",
        },
        "console": {
            "format": "[%(levelname)s] %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "console",
        },
        "json": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}


def deployed_logging() -> Dict[str, Any]:
    """Logging for staging and production: JSON lines for Cloud Logging.

    Django logs every 4xx response as a WARNING on ``django.request`` ("Not
    Found: /.env"), nearly all of them bots probing for files the site doesn't
    have. Cloud Run's request log already records each response's status, so
    only that logger's errors (5xx responses) are kept.
    """
    config = copy.deepcopy(LOGGING)
    config["root"]["handlers"] = ["json"]
    config["root"]["level"] = "INFO"
    config["loggers"] = {"django.request": {"level": "ERROR"}}
    return config
