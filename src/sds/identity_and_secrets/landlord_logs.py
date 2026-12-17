"""The landlord's contract for reading the logs of one of the client's apps or databases, stated
here once, and its caller, part of the secret store module's landlord caller (D-130). What every
ask shares, the name, the one refusal, and how an ask is sent (`Asker`), is in `landlord_replies`.

- The ask: one `POST` to `LOGS_PATH` on the landlord's host, with the body
  `{"resource": "<name>", "lines": <lines>}` and nothing else. The name is the landlord's for one
  of the client's apps or databases; the lines are a whole number from 1 to `MOST_LINES`, the
  most the caller wants from the end of the container's logs. Lines of another shape are the
  caller's mistake and raise `ValueError` before anything is sent.
- `200`: read. Exactly `{"resource", "logs"}`: the name asked, and the logs' last lines as text,
  at most the lines asked and `MOST_LOG_BYTES` bytes as UTF-8. The landlord gives fewer when its
  own caps on lines and bytes are lower; it never says it cut them.
- `403`: the landlord's one refusal.
- Anything else couldn't check, and the landlord's text never reaches a reason.

An app's logs may hold a secret (rule 23), so their text goes only to the part that asked: it's a
`LogText`, whose text only `reveal()` gives. Its `repr` gives only its size, and it can't be
pickled, copied, or written as JSON, so it reaches no log line and no record.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn, TypeGuard

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import check_rest, check_whole
from sds.identity_and_secrets.landlord_launch_run import utf8_size
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_STATUS,
    RESOURCE,
    Asker,
    Refusal,
    is_a_name,
    is_the_refusal,
)

LOGS_PATH: Final = "/v1/logs"
LINES_KEY: Final = "lines"
LOGS_KEY: Final = "logs"
LOGS_ASK_KEYS: Final = frozenset({RESOURCE, LINES_KEY})
READ_STATUS: Final = 200
# Coolify's own most lines for one read of a container's logs.
MOST_LINES: Final = 10_000
MOST_LOG_BYTES: Final = 1_048_576


class LogText:
    """The text of one read of logs, which may hold a secret. Only `reveal()` gives it."""

    __slots__ = ("_text",)

    def __init__(self, text: str) -> None:
        if not isinstance(text, str):
            raise ValueError("logs are text")
        self._text = text

    def reveal(self) -> str:
        return self._text

    def __repr__(self) -> str:
        return f"LogText({len(self._text.splitlines())} lines)"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return format(repr(self), spec)

    def __reduce_ex__(self, _protocol: object) -> NoReturn:
        raise TypeError("logs are never pickled or copied")


class Logs(Enum):
    READ = "read"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class LogsAnswer:
    """Read gives the name and the logs; refused gives the refusal; couldn't check gives a reason.
    Each gives nothing else."""

    answer: Logs
    resource: str | None = None
    logs: LogText | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Logs) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Logs`, and its reason is text")
        read = self.answer is Logs.READ
        if read is not (is_a_name(self.resource) and isinstance(self.logs, LogText)):
            raise ValueError("read gives the name and the logs")
        if not read and (self.resource, self.logs) != (None, None):
            raise ValueError("only read gives the name and the logs")
        check_rest(self.answer is Logs.REFUSED, self.answer is Logs.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def is_a_count(lines: object) -> bool:
    """Whether `lines` is the contract's: a whole number from 1 to `MOST_LINES`."""
    return type(lines) is int and 1 <= lines <= MOST_LINES


def logs_answer_from(status: int, body: bytes, resource: str, lines: int) -> LogsAnswer:
    """The answer the landlord's reply gives to the ask for `lines` of `resource`'s logs."""
    if status == READ_STATUS:
        given = object_from(body)
        if given is None or set(given) != {RESOURCE, LOGS_KEY} or given[RESOURCE] != resource:
            return couldnt_read_logs("the landlord's logs aren't exactly the name and the logs")
        text = given[LOGS_KEY]
        if not _is_logs_text(text, lines):
            return couldnt_read_logs(
                f"the landlord's logs aren't text of at most {lines} lines and "
                f"{MOST_LOG_BYTES} bytes"
            )
        return LogsAnswer(Logs.READ, resource=resource, logs=LogText(text))
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_read_logs("the landlord's 403 reply isn't the contract's one refusal")
        return LogsAnswer(Logs.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_read_logs(f"the landlord answered {status}, which its contract doesn't name")


def _is_logs_text(text: object, lines: int) -> TypeGuard[str]:
    if not isinstance(text, str):
        return False
    size = utf8_size(text)
    return size is not None and size <= MOST_LOG_BYTES and len(text.splitlines()) <= lines


def couldnt_read_logs(reason: str) -> LogsAnswer:
    return LogsAnswer(Logs.COULDNT_CHECK, reason=reason)


class LogsCaller:
    """Asks the landlord for the logs of one of the client's apps or databases, through `asker`,
    and hands them only to the part that asked."""

    def __init__(self, asker: Asker) -> None:
        if not isinstance(asker, Asker):
            raise ValueError("a caller sends through an `Asker`")
        self._asker = asker

    def __repr__(self) -> str:
        return f"LogsCaller({self._asker!r})"

    def read_logs(self, resource: str, lines: int) -> LogsAnswer:
        """The last `lines` of the logs of the client's app or database the landlord names
        `resource`, or fewer. Asking again is safe: it reads them again."""
        check_whole(lines, "the lines asked", MOST_LINES)
        if not is_a_name(resource):
            return LogsAnswer(Logs.REFUSED, refusal=Refusal.NOT_A_NAME)
        reply = self._asker.ask(LOGS_PATH, {RESOURCE: resource, LINES_KEY: lines})
        if isinstance(reply, str):
            return couldnt_read_logs(reply)
        return logs_answer_from(reply.status, reply.body, resource, lines)
