"""A GitHub read's answer: the answer, not there, or couldn't check (build quality 2).

A check's `Answer` from `sds.checks.result` is passed, failed, or couldn't check, which a read
isn't: a pull request's state is neither passed nor failed. So a read has its own three answers.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn


class Read(Enum):
    THE_ANSWER = "the answer"
    NOT_THERE = "not there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare it with `is`")


@dataclass(frozen=True)
class GitHubAnswer[T]:
    """What one read found. Only the answer holds a value; couldn't check says why.

    `asked` names what was read, such as "pull request 7", in the caller's own terms.
    """

    asked: str
    answer: Read
    value: T | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("an answer's question and reason are text")
        if not isinstance(self.answer, Read):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if (self.value is not None) is not (self.answer is Read.THE_ANSWER):
            raise ValueError("only the answer holds a value, and it always does")
        if (self.answer is Read.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `answer` with `is`")


class CouldntCheck(Exception):
    """Raised inside a read, and given out as its couldn't check answer, with the reason."""
