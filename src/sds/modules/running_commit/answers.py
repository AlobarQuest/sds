"""A running-commit read's answer: reported, or couldn't check (build quality 2).

A check's `Answer` from `sds.checks.result` is passed, failed, or couldn't check, which a read
isn't: the commit an app reports is neither. The read compares it with nothing, so it has two
answers, with couldn't check never read as reported.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn

from sds.checks.word_list import COMMIT


class Report(Enum):
    REPORTED = "reported"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has two answers; compare it with `is`")


@dataclass(frozen=True)
class RunningCommitAnswer:
    """What one read came to. Only reported gives the commit, 40 lowercase hex characters;
    couldn't check gives a reason."""

    answer: Report
    commit: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Report):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if not isinstance(self.reason, str):
            raise ValueError("an answer's reason is text")
        reported = self.answer is Report.REPORTED
        if (self.commit is not None) is not reported:
            raise ValueError("only reported gives a commit, and it always does")
        if reported and (type(self.commit) is not str or COMMIT.fullmatch(self.commit) is None):
            raise ValueError("a reported commit is 40 lowercase hex characters")
        if reported is bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason; reported gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has two answers; compare its `answer` with `is`")
