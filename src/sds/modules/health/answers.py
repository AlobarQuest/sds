"""A health read's answer: passed, failed, or couldn't check (build quality 2).

The answer is a check's `Answer` from `sds.checks.result`, so it has that answer's three values
and can't be read as true or false. Passed gives no reason; failed and couldn't check each give
one, so couldn't check is never read as passed or failed.
"""

from dataclasses import dataclass
from typing import NoReturn

from sds.checks.result import Answer


@dataclass(frozen=True)
class HealthAnswer:
    """What one health read came to."""

    answer: Answer
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Answer):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if not isinstance(self.reason, str):
            raise ValueError("an answer's reason is text")
        if (self.answer is Answer.PASSED) is bool(self.reason.strip()):
            raise ValueError("failed and couldn't check give a reason; passed gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a health read has three answers; compare its `answer` with `is`")
