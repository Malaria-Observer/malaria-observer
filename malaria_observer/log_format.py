"""Log records as one JSON object per line, in the shape Cloud Logging reads.

Cloud Run passes every line a service writes to stdout to Cloud Logging, and
reads a line that is a JSON object as a structured entry: ``severity`` sets the
entry's severity, so filters and alerts on it work, and ``message`` is its text.
``json.dumps`` escapes quotes, backslashes and newlines in the message (a
request path can hold any of them), so each record stays one valid line, and a
traceback stays in the same entry instead of following it as plain text.
"""

import json
import logging
from datetime import UTC, datetime


class CloudLoggingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        if record.exc_text:
            message = f"{message}\n{record.exc_text}"
        if record.stack_info:
            message = f"{message}\n{self.formatStack(record.stack_info)}"
        created = datetime.fromtimestamp(record.created, tz=UTC)
        return json.dumps(
            {
                "severity": record.levelname,
                "time": created.isoformat(timespec="microseconds").replace(
                    "+00:00", "Z"
                ),
                "name": record.name,
                "message": message,
            }
        )
