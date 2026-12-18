"""The default branch's rule for a merge, and the pull requests a round's branch has, as GitHub's
replies give them. Each parse raises `CouldntCheck` with a fixed reason that never repeats the
reply.

The rule says whether the branch requires a pull request, and whether it refuses one that's behind
it: GitHub's strict required status checks. It's read from the branch's classic protection, which
GitHub gives only for a branch it says is protected. An unprotected branch requires nothing. A
repository's rulesets aren't read: a ruleset that requires a pull request on an unprotected branch
makes GitHub refuse the branch's move for its own reason, so the work is stuck, never merged.

A branch's protection, read whole for onboarding's readiness checks, is its rule and the status
checks it requires: none for an unprotected branch, or for a protection with no section for status
checks.

A required status check is its name and the app that has to run it: GitHub's `app_id`, which is
any app when it's null or -1 (GitHub's REST reference for branch protection). A name not of a
check's shape, an `app_id` of another shape, and one check named with two apps are couldn't check
(rule 30).

A pull request listed for the round's branch is its number, its state, whether it merged, its head
commit, and, once merged, its merge commit.
"""

from dataclasses import dataclass
from typing import Final

from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import a_check_name

STATES: Final = frozenset({"open", "closed"})
# The `app_id` GitHub gives, besides null, for a required check any app may run.
ANY_APP: Final = -1


@dataclass(frozen=True)
class BranchRule:
    """`pull_request`: the branch takes a change only through a pull request. `behind_refused`:
    GitHub refuses to merge a pull request that's behind the branch."""

    pull_request: bool
    behind_refused: bool


NO_RULE: Final = BranchRule(pull_request=False, behind_refused=False)


@dataclass(frozen=True)
class RequiredCheck:
    """A status check the branch requires: its name, and the app that has to run it, or None
    when any app may."""

    name: str
    app_id: int | None


@dataclass(frozen=True)
class Protection:
    """A branch's rule, and the status checks it requires, sorted by name."""

    rule: BranchRule
    required: tuple[RequiredCheck, ...]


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


def protection_of(protection: dict[str, object]) -> Protection:
    """The rule and the required checks a protected branch's protection gives."""
    checks = protection.get("required_status_checks")
    required = () if checks is None else required_checks_of(checks)
    return Protection(rule_of(protection), required)


def required_checks_of(body: object) -> tuple[RequiredCheck, ...]:
    """The checks GitHub's required status checks name, sorted by name. Its `contexts` and
    `checks` have to name the same checks."""
    contexts = replies.items(body, "contexts")
    checks = {_required_check(check) for check in replies.items(body, "checks")}
    names = {check.name for check in checks}
    if not all(isinstance(context, str) for context in contexts) or set(contexts) != names:
        raise CouldntCheck("GitHub's contexts and checks name different checks")
    if len(names) != len(checks):
        raise CouldntCheck("GitHub names one required check with two apps")
    return tuple(sorted(checks, key=lambda check: check.name))


def _required_check(check: object) -> RequiredCheck:
    name = replies.text(check, "context")
    try:
        a_check_name(name)
    except ValueError:
        # Not swallowed: a name of another shape is couldn't check, with this fixed reason.
        raise CouldntCheck("GitHub's required check isn't a check's name") from None
    app_id = replies.field(check, "app_id")
    if app_id is None or (type(app_id) is int and app_id == ANY_APP):
        return RequiredCheck(name, None)
    if type(app_id) is not int or app_id < 1:
        raise CouldntCheck("GitHub's app_id isn't an app's id")
    return RequiredCheck(name, app_id)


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
