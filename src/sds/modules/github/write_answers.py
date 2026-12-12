"""A write's answer: done, refused, already there, or couldn't check (build quality 2; rule 21).

Done and already there give the commit the default branch holds. Refused says why: the default
branch moved, the candidate isn't built on the commit Verify saw, or GitHub refused for its own
reason. A refusal for GitHub's own reason may also hold GitHub's message, bounded. Couldn't check
says why the outcome isn't known.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.modules.github.repository import COMMIT

# GitHub's own reason for a refusal is kept only when it's short, plain, one-line text.
GITHUBS_REASON: Final = re.compile(r"[\x20-\x7e]{1,200}")


def check_githubs_reason(githubs_reason: object, *, githubs_own: bool) -> None:
    """A refusal's `githubs_reason`: only a refusal for GitHub's own reason, `githubs_own`, holds
    it, and it's always short, plain, one-line text."""
    if not githubs_own:
        raise ValueError("only a refusal for GitHub's own reason holds GitHub's reason")
    if not isinstance(githubs_reason, str) or GITHUBS_REASON.fullmatch(githubs_reason) is None:
        raise ValueError("GitHub's reason is 1 to 200 printable ASCII characters")


class Put(Enum):
    DONE = "done"
    REFUSED = "refused"
    ALREADY_THERE = "already there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a write has four answers; compare it with `is`")


class Why(Enum):
    BRANCH_MOVED = "the default branch isn't at the commit Verify saw"
    CANDIDATE = "the candidate isn't built on the commit Verify saw"
    GITHUB = "GitHub refused the write"


@dataclass(frozen=True)
class PutAnswer:
    """What one write did. `asked` names the write; `reason` never holds a secret's value.

    `githubs_reason` is GitHub's own message, never SDS's words, and only a refusal for GitHub's
    own reason may hold it.
    """

    asked: str
    answer: Put
    commit: str | None = None
    why: Why | None = None
    reason: str = ""
    githubs_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("a write's question and reason are text")
        if not isinstance(self.answer, Put):
            raise ValueError(f"not a write's answer: {type(self.answer).__name__}")
        holds = self.answer in {Put.DONE, Put.ALREADY_THERE}
        if (self.commit is not None) is not holds:
            raise ValueError("done and already there give the branch's commit; nothing else does")
        if self.commit is not None and COMMIT.fullmatch(self.commit) is None:
            raise ValueError("a commit is 40 lowercase hex characters")
        if (self.why is not None) is not (self.answer is Put.REFUSED):
            raise ValueError("refused says why; nothing else does")
        if self.why is not None and not isinstance(self.why, Why):
            raise ValueError(f"not a refusal's case: {type(self.why).__name__}")
        if holds is bool(self.reason.strip()):
            raise ValueError("refused and couldn't check give a reason; the others give none")
        if self.githubs_reason is not None:
            check_githubs_reason(self.githubs_reason, githubs_own=self.why is Why.GITHUB)

    def __bool__(self) -> NoReturn:
        raise TypeError("a write has four answers; compare its `answer` with `is`")
