"""The default branch's rule for a merge, and the pull requests a round's branch has, as GitHub's
replies give them. Each parse raises `CouldntCheck` with a fixed reason that never repeats the
reply.

The rule says whether the branch requires a pull request, and whether it refuses one that's behind
it: GitHub's strict required status checks. It's read from the branch's classic protection, which
GitHub gives only for a branch it says is protected. An unprotected branch requires nothing. A
repository's rulesets aren't read: a ruleset that requires a pull request on an unprotected branch
makes GitHub refuse the branch's move for its own reason, so the work is stuck, never merged.

A pull request listed for the round's branch is its number, its state, whether it merged, its head
commit, and, once merged, its merge commit.
"""

from dataclasses import dataclass
from typing import Final

from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck

STATES: Final = frozenset({"open", "closed"})


@dataclass(frozen=True)
class BranchRule:
    """`pull_request`: the branch takes a change only through a pull request. `behind_refused`:
    GitHub refuses to merge a pull request that's behind the branch."""

    pull_request: bool
    behind_refused: bool


NO_RULE: Final = BranchRule(pull_request=False, behind_refused=False)


@dataclass(frozen=True)
class Listed:
    number: int
    open: bool
    head: str
    merge_commit: str | None


def is_protected(branch: dict[str, object]) -> bool:
    """Whether GitHub's reply for a branch says it's protected."""
    return replies.flag(branch, "protected")


def rule_of(protection: dict[str, object]) -> BranchRule:
    """The rule a protected branch's protection gives. A section GitHub leaves out isn't set."""
    checks = protection.get("required_status_checks")
    behind_refused = checks is not None and replies.flag(checks, "strict")
    reviews = protection.get("required_pull_request_reviews")
    if reviews is not None and not isinstance(reviews, dict):
        raise CouldntCheck("GitHub's required_pull_request_reviews isn't an object")
    return BranchRule(pull_request=reviews is not None, behind_refused=behind_refused)


def listed(item: object, head: str, base: str) -> Listed:
    """One pull request from GitHub's list for `head` into `base`."""
    if replies.text(replies.field(item, "head"), "ref") != head:
        raise CouldntCheck("GitHub listed a pull request from another branch")
    if replies.text(replies.field(item, "base"), "ref") != base:
        raise CouldntCheck("GitHub listed a pull request into another branch")
    state = replies.one_of(item, "state", STATES)
    merged = replies.field(item, "merged_at") is not None
    if merged and state != "closed":
        raise CouldntCheck("GitHub says the pull request merged but is still open")
    merge = replies.commit(item, "merge_commit_sha") if merged else None
    head_commit = replies.commit(replies.field(item, "head"), "sha")
    return Listed(replies.whole_number(item, "number"), state == "open", head_commit, merge)
