"""A write's answer: done, merged, refused, already there, or couldn't check (build quality 2; rule
21).

Done and already there give the commit the default branch holds. Merged is the write through a pull
request, for a default branch that requires one: it gives the merge commit, its tree, and the
candidate's tree, so Release can match the files (rule 27). Refused says why: the default branch
moved, the candidate isn't built on the commit Verify saw, the default branch requires a pull
request and doesn't refuse one that's behind it, or GitHub refused for its own reason. A refusal for
GitHub's own reason may also hold GitHub's message, bounded. Couldn't check says why the outcome
isn't known.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.identity_and_secrets.values import SecretValue, scrub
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
    MERGED = "merged through a pull request"
    REFUSED = "refused"
    ALREADY_THERE = "already there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a write has five answers; compare it with `is`")


# The answers that put the candidate on the default branch, each with the commit it gives.
LANDED: Final = frozenset({Put.DONE, Put.MERGED, Put.ALREADY_THERE})


class Why(Enum):
    BRANCH_MOVED = "the default branch isn't at the commit Verify saw"
    CANDIDATE = "the candidate isn't built on the commit Verify saw"
    NO_BEHIND_RULE = (
        "the default branch requires a pull request, and doesn't refuse one that's behind it"
    )
    GITHUB = "GitHub refused the write"


@dataclass(frozen=True)
class PutAnswer:
    """What one write did. `asked` names the write; `reason` never holds a secret's value.

    `githubs_reason` is GitHub's own message, never SDS's words, and only a refusal for GitHub's
    own reason may hold it. `tree` is the merge commit's tree and `candidate_tree` the candidate's,
    and only merged holds them.
    """

    asked: str
    answer: Put
    commit: str | None = None
    why: Why | None = None
    reason: str = ""
    githubs_reason: str | None = None
    tree: str | None = None
    candidate_tree: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asked, str) or not isinstance(self.reason, str):
            raise ValueError("a write's question and reason are text")
        if not isinstance(self.answer, Put):
            raise ValueError(f"not a write's answer: {type(self.answer).__name__}")
        holds = self.answer in LANDED
        if (self.commit is not None) is not holds:
            raise ValueError("a write that landed gives its commit; nothing else does")
        merged = self.answer is Put.MERGED
        trees = (self.tree, self.candidate_tree)
        if any((tree is not None) is not merged for tree in trees):
            raise ValueError("merged gives both trees; nothing else gives either")
        commits = [self.commit, *trees] if merged else [self.commit]
        if any(each is not None and COMMIT.fullmatch(each) is None for each in commits):
            raise ValueError("a commit and a tree are 40 lowercase hex characters")
        if (self.why is not None) is not (self.answer is Put.REFUSED):
            raise ValueError("refused says why; nothing else does")
        if self.why is not None and not isinstance(self.why, Why):
            raise ValueError(f"not a refusal's case: {type(self.why).__name__}")
        if holds is bool(self.reason.strip()):
            raise ValueError("refused and couldn't check give a reason; the others give none")
        if self.githubs_reason is not None:
            check_githubs_reason(self.githubs_reason, githubs_own=self.why is Why.GITHUB)

    def __bool__(self) -> NoReturn:
        raise TypeError("a write has five answers; compare its `answer` with `is`")


def refused(
    asked: str, why: Why, reason: str, token: SecretValue, message: str | None = None
) -> PutAnswer:
    """A refusal, with `token` scrubbed from its reason. GitHub's `message`, if any, is given as
    GitHub's reason only when scrubbing the token from it changes nothing."""
    githubs_reason = message if message is not None and scrub(message, [token]) == message else None
    return PutAnswer(
        asked,
        Put.REFUSED,
        why=why,
        reason=scrub(reason, [token]),
        githubs_reason=githubs_reason,
    )
