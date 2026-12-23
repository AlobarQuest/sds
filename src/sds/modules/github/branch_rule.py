"""The default branch's rule for a merge, and the pull requests a round's branch has, as GitHub's
replies give them. Each parse raises `CouldntCheck` with a fixed reason that never repeats the
reply.

The rule says whether the branch requires a pull request, and whether it refuses one that's behind
it: GitHub's strict required status checks. It's read from the branch's classic protection, which
GitHub gives only for a branch it says is protected. An unprotected branch requires nothing. The
rule doesn't hold what a repository's rulesets add: a ruleset that requires a pull request on an
unprotected branch makes GitHub refuse the branch's move for its own reason, so the work is stuck,
never merged.

A branch's protection, read whole for onboarding's readiness checks, is its rule and the status
checks it requires: none for an unprotected branch, or for a protection with no section for status
checks. It also says whether a person has to approve a change, by the protection or by a ruleset,
and the checks a ruleset requires (`branch_ruleset`).

One check named with two apps is couldn't check (rule 30).

A pull request listed for the round's branch is its number, its state, whether it merged, its head
commit, and, once merged, its merge commit.
"""

from dataclasses import dataclass
from typing import Final

from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_ruleset import (
    RequiredCheck,
    Ruleset,
    required_check,
    requires_a_review,
)

STATES: Final = frozenset({"open", "closed"})


@dataclass(frozen=True)
class BranchRule:
    """`pull_request`: the branch takes a change only through a pull request. `behind_refused`:
    GitHub refuses to merge a pull request that's behind the branch."""

    pull_request: bool
    behind_refused: bool


NO_RULE: Final = BranchRule(pull_request=False, behind_refused=False)


@dataclass(frozen=True)
class Protection:
    """A branch's rule; the status checks its protection requires, sorted by name; whether a person
    has to approve a change; the checks a ruleset requires, sorted by name; and whether a ruleset
    refuses the way SDS merges, which follows the protection alone: it requires a merge queue, or a
    pull request the protection doesn't. Verify reads the protection's checks alone."""

    rule: BranchRule
    required: tuple[RequiredCheck, ...]
    review: bool = False
    by_ruleset: tuple[RequiredCheck, ...] = ()
    merge_refused: bool = False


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


def protection_of(protection: dict[str, object], added: Ruleset) -> Protection:
    """What a protected branch's protection gives, with what the rulesets on it `added`."""
    checks = protection.get("required_status_checks")
    required = () if checks is None else required_checks_of(checks)
    reviews = protection.get("required_pull_request_reviews")
    review = added.review or (reviews is not None and requires_a_review(reviews))
    refused = added.merge_queue or (added.pull_request and reviews is None)
    return Protection(rule_of(protection), required, review, added.required, refused)


def required_checks_of(body: object) -> tuple[RequiredCheck, ...]:
    """The checks GitHub's required status checks name, sorted by name. Its `contexts` and
    `checks` have to name the same checks."""
    contexts = replies.items(body, "contexts")
    checks = {required_check(check, "app_id") for check in replies.items(body, "checks")}
    names = {check.name for check in checks}
    if not all(isinstance(context, str) for context in contexts) or set(contexts) != names:
        raise CouldntCheck("GitHub's contexts and checks name different checks")
    if len(names) != len(checks):
        raise CouldntCheck("GitHub names one required check with two apps")
    return tuple(sorted(checks, key=lambda check: check.name))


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
