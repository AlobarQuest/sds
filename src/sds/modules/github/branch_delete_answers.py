"""A round's branch delete's answer: deleted, left, already gone, or couldn't check.

Four answers, as a branch write has (build quality 2; rule 21). Left says the branch's head isn't
SDS's commit, so the branch is left as it is, and gives the head a read of the branch returned.
Already gone says no such branch is there: the delete's goal already holds. Couldn't check says
why, in fixed words.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn

from sds.modules.github.repository import COMMIT


class BranchDelete(Enum):
    DELETED = "deleted"
    LEFT = "left"
    ALREADY_GONE = "already gone"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a branch delete has four answers; compare it with `is`")


@dataclass(frozen=True)
class DeleteAnswer:
    """What one round's branch delete did. `asked` names the branch and the commit it deletes;
    `head` is the branch's head when it's left; `reason` never holds a secret's value or GitHub's
    words."""

    asked: str
    answer: BranchDelete
    head: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("a branch delete's question and reason are text")
        if not isinstance(self.answer, BranchDelete):
            raise ValueError(f"not a branch delete's answer: {type(self.answer).__name__}")
        if (self.head is not None) is not (self.answer is BranchDelete.LEFT):
            raise ValueError("left gives the branch's head; nothing else does")
        if self.head is not None and COMMIT.fullmatch(self.head) is None:
            raise ValueError("a commit is 40 lowercase hex characters")
        if (self.answer is BranchDelete.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the others give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a branch delete has four answers; compare its `answer` with `is`")
