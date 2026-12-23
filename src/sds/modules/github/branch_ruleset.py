"""What the rulesets on a branch add to its protection: whether a person has to approve a change,
the status checks required, and whether a pull request or a merge queue is. GitHub gives every
active rule that applies to a branch as one list
(https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch), each with its `type` and,
for a pull request's and the status checks', its `parameters`. A rule of any other type isn't read.

A required status check is its name and the app that has to run it, which GitHub's protection gives
as `app_id` and a ruleset as `integration_id`. It's any app when it's null or -1, or when a ruleset
leaves it out. A name not of a check's shape and an app of another shape are couldn't check, as is
a rule of another shape (rule 30). No reason repeats the reply.
"""

from dataclasses import dataclass
from typing import Final

from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import a_check_name

# The app GitHub gives, besides null, for a required check any app may run.
ANY_APP: Final = -1
PULL_REQUEST: Final = "pull_request"
MERGE_QUEUE: Final = "merge_queue"
STATUS_CHECKS: Final = "required_status_checks"
# What makes a person's approval required even where the count of approvals is none: the code's
# owners, by a protection's name for it and a ruleset's, and someone other than who pushed last.
APPROVED_BY: Final = (
    "require_code_owner_reviews",
    "require_code_owner_review",
    "require_last_push_approval",
)


@dataclass(frozen=True)
class RequiredCheck:
    """A status check the branch requires: its name, and the app that has to run it, or None
    when any app may."""

    name: str
    app_id: int | None


@dataclass(frozen=True)
class Ruleset:
    """`review`: a person has to approve a change. `required`: the checks required, by name.
    `pull_request` and `merge_queue`: a change has to come by one."""

    review: bool
    required: tuple[RequiredCheck, ...]
    pull_request: bool = False
    merge_queue: bool = False


def ruleset_of(rules: list[object]) -> Ruleset:
    """What GitHub's list of the rules active on a branch adds."""
    review = False
    required: set[RequiredCheck] = set()
    kinds: set[str] = set()
    for rule in rules:
        kind = replies.text(rule, "type")
        kinds.add(kind)
        if kind == PULL_REQUEST:
            review = requires_a_review(replies.field(rule, "parameters")) or review
        elif kind == STATUS_CHECKS:
            listed = replies.items(replies.field(rule, "parameters"), STATUS_CHECKS)
            required |= {required_check(_with_an_app(check), "integration_id") for check in listed}
    by_name = tuple(sorted(required, key=lambda each: (each.name, each.app_id or 0)))
    return Ruleset(review, by_name, PULL_REQUEST in kinds, MERGE_QUEUE in kinds)


def requires_a_review(reviews: object) -> bool:
    """Whether a rule for pull requests, a protection's or a ruleset's, needs a person's approval.
    A count GitHub leaves out is couldn't check; a flag it leaves out isn't set."""
    count = replies.whole_number(reviews, "required_approving_review_count")
    given = reviews if isinstance(reviews, dict) else {}
    return count > 0 or any([replies.flag(given, each) for each in APPROVED_BY if each in given])


def required_check(check: object, app: str) -> RequiredCheck:
    """The check GitHub's `check` requires, whose app is under the key `app`."""
    name = replies.text(check, "context")
    try:
        a_check_name(name)
    except ValueError:
        # Not swallowed: a name of another shape is couldn't check, with this fixed reason.
        raise CouldntCheck("GitHub's required check isn't a check's name") from None
    app_id = replies.field(check, app)
    if app_id is None or (type(app_id) is int and app_id == ANY_APP):
        return RequiredCheck(name, None)
    if type(app_id) is not int or app_id < 1:
        raise CouldntCheck(f"GitHub's {app} isn't an app's id")
    return RequiredCheck(name, app_id)


def _with_an_app(check: object) -> object:
    """`check`, with no app where a ruleset leaves it out."""
    return {"integration_id": None} | check if isinstance(check, dict) else check
