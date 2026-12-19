"""Tests for the JSON log lines that staging and production write for Cloud Logging."""

import io
import json
import logging
from collections.abc import Iterator
from datetime import datetime

import pytest

from malaria_observer.log_format import CloudLoggingFormatter


@pytest.fixture
def logger() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(CloudLoggingFormatter())
    log = logging.getLogger("malaria_observer.test_log_format")
    log.addHandler(handler)
    log.setLevel(logging.DEBUG)
    log.propagate = False
    yield log, stream
    log.removeHandler(handler)


def lines(stream: io.StringIO) -> list[str]:
    return stream.getvalue().splitlines()


@pytest.mark.parametrize(
    "level", [logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR]
)
def test_severity_is_the_records_level(
    logger: tuple[logging.Logger, io.StringIO], level: int
) -> None:
    log, stream = logger
    log.log(level, "hello")
    entry = json.loads(lines(stream)[0])
    assert entry["severity"] == logging.getLevelName(level)
    assert entry["name"] == "malaria_observer.test_log_format"
    assert entry["message"] == "hello"
    assert "level" not in entry


def test_quotes_backslashes_and_newlines_stay_on_one_valid_line(
    logger: tuple[logging.Logger, io.StringIO],
) -> None:
    log, stream = logger
    message = 'Not Found: /"/st\\x\nsecond line'
    log.warning(message)
    [line] = lines(stream)
    assert json.loads(line)["message"] == message


def test_arguments_are_merged_into_the_message(
    logger: tuple[logging.Logger, io.StringIO],
) -> None:
    log, stream = logger
    log.warning("Not Found: %s", "/.env")
    assert json.loads(lines(stream)[0])["message"] == "Not Found: /.env"


def test_traceback_is_in_the_same_entry(
    logger: tuple[logging.Logger, io.StringIO],
) -> None:
    log, stream = logger
    try:
        raise ValueError("broken")
    except ValueError:
        log.exception("Internal Server Error: /x")
    [line] = lines(stream)
    entry = json.loads(line)
    assert entry["severity"] == "ERROR"
    assert entry["message"].startswith("Internal Server Error: /x\nTraceback")
    assert "ValueError: broken" in entry["message"]


def test_time_is_utc_with_a_z(logger: tuple[logging.Logger, io.StringIO]) -> None:
    log, stream = logger
    log.info("hello")
    time = json.loads(lines(stream)[0])["time"]
    assert time.endswith("Z")
    assert datetime.fromisoformat(time).utcoffset() is not None
