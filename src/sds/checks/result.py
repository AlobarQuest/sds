"""The result of a check: one of three answers, and no way to read it as true or false."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import NoReturn


class Answer(Enum):
    PASSED = "passed"
    FAILED = "failed"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an answer is one of three; compare it with `is`")


@dataclass(frozen=True)
class Result:
    """One check's answer. `examined` says what the check looked at.

    `notes` are lines printed after the answer. They never change it.
    """

    check: str
    answer: Answer
    reason: str = ""
    examined: str = ""
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Answer):
            raise TypeError(f"not an answer: {self.answer!r}")
        if not self.check.strip():
            raise ValueError("a result needs its check's name")
        has_reason = self.reason.strip() != ""
        if has_reason is (self.answer is Answer.PASSED):
            raise ValueError("failed and couldn't check need a reason; passed has none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a result has three answers; compare its `answer` with `is`")

    def __str__(self) -> str:
        examined = f" ({self.examined})" if self.examined else ""
        reason = f": {self.reason}" if self.reason else ""
        return f"{self.check}: {self.answer.value}{examined}{reason}"


def combine(check: str, results: Sequence[Result]) -> Result:
    """Failed outranks couldn't check, which outranks passed. No results is couldn't check."""
    if not results:
        return Result(check, Answer.COULDNT_CHECK, "there are no results to combine")
    for answer in (Answer.FAILED, Answer.COULDNT_CHECK):
        names = [result.check for result in results if result.answer is answer]
        if names:
            return Result(check, answer, ", ".join(names))
    return Result(check, Answer.PASSED)
