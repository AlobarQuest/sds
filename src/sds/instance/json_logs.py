"""Every log line is one JSON object on stdout, with its level and a UTC time (Code Brain 3).

Given `instance`, the instance's own name from its settings, every line has it as `instance`, on
every thread, so one instance's lines are told from another's. A process whose settings aren't read
yet, or were refused, has no name to give.

`configure_logging` sets structlog's lines. `server_log_config` is the standard library's logging
configuration for a web server's own lines, rendered by the same processors. A server line with an
exception names its type alone, never its text or its stack, which can hold a secret (Code Brain 5).
"""

from collections.abc import Mapping, MutableMapping
from typing import Any, Final

import structlog
from structlog.typing import Processor

_STAMPED: Final = (
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
)


def _error_type_alone(_logger: object, _method: str, event: dict[str, Any]) -> dict[str, Any]:
    error = event.pop("exc_info", None)
    if isinstance(error, tuple) and error and isinstance(error[0], type):
        event["error"] = error[0].__name__
    return event


def _names(instance: str | None) -> tuple[Processor, ...]:
    """What puts `instance` on a line, or nothing without one."""

    def named(_logger: object, _method: str, event: MutableMapping[str, Any]) -> Mapping[str, Any]:
        return {**event, "instance": instance}

    return () if instance is None else (named,)


def configure_logging(instance: str | None = None) -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            *_STAMPED,
            *_names(instance),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(),
    )


def server_log_config(instance: str | None = None) -> dict[str, Any]:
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
                "foreign_pre_chain": [*_STAMPED, _error_type_alone, *_names(instance)],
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
