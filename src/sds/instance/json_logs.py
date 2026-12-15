"""Every log line is one JSON object on stdout, with its level and a UTC time (Code Brain 3).

`configure_logging` sets structlog's lines. `server_log_config` is the standard library's logging
configuration for a web server's own lines, rendered by the same processors. A server line with an
exception names its type alone, never its text or its stack, which can hold a secret (Code Brain 5).
"""

from typing import Any, Final

import structlog

_STAMPED: Final = (
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
)


def _error_type_alone(_logger: object, _method: str, event: dict[str, Any]) -> dict[str, Any]:
    error = event.pop("exc_info", None)
    if isinstance(error, tuple) and error and isinstance(error[0], type):
        event["error"] = error[0].__name__
    return event


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            *_STAMPED,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(),
    )


def server_log_config() -> dict[str, Any]:
    """For `logging.config.dictConfig`: every line to stdout as JSON, at info and above."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "json": {
                "()": structlog.stdlib.ProcessorFormatter,
                "processors": [
                    structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                    structlog.processors.JSONRenderer(),
                ],
                "foreign_pre_chain": [*_STAMPED, _error_type_alone],
            }
        },
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "formatter": "json",
                "stream": "ext://sys.stdout",
            }
        },
        "root": {"handlers": ["stdout"], "level": "INFO"},
    }
