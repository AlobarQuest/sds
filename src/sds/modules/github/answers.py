"""A GitHub read's answer: the answer, not there, or couldn't check (build quality 2).

A check's `Answer` from `sds.checks.result` is passed, failed, or couldn't check, which a read
isn't: a pull request's state is neither passed nor failed. So a read has its own three answers.
A couldn't check holds GitHub's HTTP status where GitHub answered with one, so an alert can name
why; never GitHub's body. `with_status` says a reason with that status, in fixed words.

A couldn't check is `unusable` when GitHub sent the file whole and the file itself can't be used,
such as a lock file of an old version: reading it again gives the same, and only a change to the
file helps. Every other couldn't check may read differently the next time.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn, TypeGuard

# The range of HTTP statuses (RFC 9110, section 15).
FIRST_STATUS: Final = 100
LAST_STATUS: Final = 599


class Read(Enum):
    THE_ANSWER = "the answer"
    NOT_THERE = "not there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare it with `is`")


def is_http_status(status: object) -> TypeGuard[int]:
    return type(status) is int and FIRST_STATUS <= status <= LAST_STATUS


def with_status(reason: str, status: int | None) -> str:
    """`reason`, and GitHub's HTTP status where there is one, such as "GitHub answered 403"."""
    return reason if status is None else f"{reason}: GitHub answered {status}"


@dataclass(frozen=True)
class GitHubAnswer[T]:
    """What one read found. Only the answer holds a value; couldn't check says why.

    `asked` names what was read, such as "pull request 7", in the caller's own terms. `status`
    is GitHub's HTTP status, for a couldn't check where GitHub answered with one; else None.
    `unusable` is true only for a couldn't check whose file was read and can't be used as it is.
    """

    asked: str
    answer: Read
    value: T | None = None
    reason: str = ""
    status: int | None = None
    unusable: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("an answer's question and reason are text")
        if not isinstance(self.answer, Read):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if (self.value is not None) is not (self.answer is Read.THE_ANSWER):
            raise ValueError("only the answer holds a value, and it always does")
        if (self.answer is Read.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")
        if self.status is not None:
            if self.answer is not Read.COULDNT_CHECK:
                raise ValueError("only couldn't check holds GitHub's status")
            if not is_http_status(self.status):
                raise ValueError("GitHub's status is an HTTP status")
        if self.unusable and self.answer is not Read.COULDNT_CHECK:
            raise ValueError("only couldn't check says the file can't be used")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `answer` with `is`")


class CouldntCheck(Exception):
    """Raised inside a read, and given out as its couldn't check answer, with the reason, and
    GitHub's HTTP status when GitHub answered with one that isn't the read's."""

    def __init__(self, reason: str, *, status: int | None = None) -> None:
        super().__init__(reason)
        self.status = status


class Unusable(CouldntCheck):
    """Raised when a file was read whole and can't be used as it is."""
