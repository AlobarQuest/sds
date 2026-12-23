"""A rollback's answer: done, already there, refused, or couldn't check (build quality 2; rule 21).

Done gives the revert commit the rollback's own branch now holds, and its tree: the tree of the
commit before the merge. Already there gives the head a run before wrote: a commit of that tree,
whose one parent is the merged commit. Refused says why: the default branch moved off the merged
commit, the merged commit isn't the one the work names, the rollback's branch holds something else,
or GitHub refused for its own reason, which may also hold GitHub's message, bounded. Couldn't check
says why the outcome isn't known.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn

from sds.modules.github.repository import COMMIT
from sds.modules.github.write_answers import check_githubs_reason


class Revert(Enum):
    DONE = "done"
    ALREADY_THERE = "already there"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a rollback has four answers; compare it with `is`")


class Why(Enum):
    BRANCH_MOVED = "the default branch isn't at the merged commit"
    NOT_THE_MERGE = "the merged commit's first parent isn't the commit before the merge"
    TAKEN = "the rollback's branch holds another commit"
    GITHUB = "GitHub refused the rollback"


@dataclass(frozen=True)
class RevertAnswer:
    """What one rollback did. `asked` names what it writes; `reason` never holds a secret's value or
    GitHub's words.

    `githubs_reason` is GitHub's own message, never SDS's words, and only a refusal for GitHub's
    own reason may hold it.
    """

    asked: str
    answer: Revert
    commit: str | None = None
    tree: str | None = None
    why: Why | None = None
    reason: str = ""
    githubs_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("a rollback's question and reason are text")
        if not isinstance(self.answer, Revert):
            raise ValueError(f"not a rollback's answer: {type(self.answer).__name__}")
        holds = self.answer in {Revert.DONE, Revert.ALREADY_THERE}
        if (self.commit is not None) is not holds:
            raise ValueError("done and already there give the revert commit; nothing else does")
        if (self.tree is not None) is not (self.answer is Revert.DONE):
            raise ValueError("done gives the revert commit's tree; nothing else does")
        if any(sha is not None and _not_a_commit(sha) for sha in (self.commit, self.tree)):
            raise ValueError("a commit or a tree is 40 lowercase hex characters")
        if (self.why is not None) is not (self.answer is Revert.REFUSED):
            raise ValueError("refused says why; nothing else does")
        if self.why is not None and not isinstance(self.why, Why):
            raise ValueError(f"not a refusal's case: {type(self.why).__name__}")
        if holds is bool(self.reason.strip()):
            raise ValueError("refused and couldn't check give a reason; the others give none")
        if self.githubs_reason is not None:
            check_githubs_reason(self.githubs_reason, githubs_own=self.why is Why.GITHUB)

    def __bool__(self) -> NoReturn:
        raise TypeError("a rollback has four answers; compare its `answer` with `is`")


def _not_a_commit(sha: object) -> bool:
    return not isinstance(sha, str) or COMMIT.fullmatch(sha) is None
