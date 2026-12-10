"""A round's branch write's answer: done, already there, refused, or couldn't check.

Four answers, as a write to the default branch has (build quality 2; rule 21).
Done and already there give the commit the round's branch holds. Refused says why: the branch is
taken, holding a commit that isn't the round's, or GitHub refused for its own reason. A refusal for
GitHub's own reason may also hold GitHub's message, bounded. Couldn't check says why the outcome
isn't known.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn

from sds.modules.github.repository import COMMIT
from sds.modules.github.write_answers import GITHUBS_REASON


class BranchWrite(Enum):
    DONE = "done"
    ALREADY_THERE = "already there"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a branch write has four answers; compare it with `is`")


class Why(Enum):
    TAKEN = "the branch is taken: it holds a commit that isn't the round's"
    GITHUB = "GitHub refused the write"


@dataclass(frozen=True)
class BranchAnswer:
    """What one round's branch write did. `asked` names the write; `reason` never holds a secret's
    value, a file's content, or a path.

    `githubs_reason` is GitHub's own message, never SDS's words, and only a refusal for GitHub's
    own reason may hold it.
    """

    asked: str
    answer: BranchWrite
    commit: str | None = None
    why: Why | None = None
    reason: str = ""
    githubs_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("a branch write's question and reason are text")
        if not isinstance(self.answer, BranchWrite):
            raise ValueError(f"not a branch write's answer: {type(self.answer).__name__}")
        holds = self.answer in {BranchWrite.DONE, BranchWrite.ALREADY_THERE}
        if (self.commit is not None) is not holds:
            raise ValueError("done and already there give the branch's commit; nothing else does")
        if self.commit is not None and COMMIT.fullmatch(self.commit) is None:
            raise ValueError("a commit is 40 lowercase hex characters")
        if (self.why is not None) is not (self.answer is BranchWrite.REFUSED):
            raise ValueError("refused says why; nothing else does")
        if self.why is not None and not isinstance(self.why, Why):
            raise ValueError(f"not a refusal's case: {type(self.why).__name__}")
        if holds is bool(self.reason.strip()):
            raise ValueError("refused and couldn't check give a reason; the others give none")
        if self.githubs_reason is not None:
            self._check_githubs_reason(self.githubs_reason)

    def _check_githubs_reason(self, githubs_reason: object) -> None:
        if self.why is not Why.GITHUB:
            raise ValueError("only a refusal for GitHub's own reason holds GitHub's reason")
        if not isinstance(githubs_reason, str) or GITHUBS_REASON.fullmatch(githubs_reason) is None:
            raise ValueError("GitHub's reason is 1 to 200 printable ASCII characters")

    def __bool__(self) -> NoReturn:
        raise TypeError("a branch write has four answers; compare its `answer` with `is`")
