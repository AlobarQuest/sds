"""Checks on what GitHub returns, before any of it is used (rule 30).

Each raises `CouldntCheck` with a reason that names the field, never GitHub's own text. A value
outside GitHub's documented set is unknown, and an unknown value is never read as a default.
"""

import json
from typing import Final

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import COMMIT

# The status and conclusion of a check run, from GitHub's REST reference. A workflow run's are
# the same values. GitHub alone sets `stale`, so it can arrive though the schema doesn't list it.
STATUSES: Final = frozenset(
    {"queued", "in_progress", "completed", "waiting", "requested", "pending"}
)
CONCLUSIONS: Final = frozenset(
    {
        "success",
        "failure",
        "neutral",
        "cancelled",
        "skipped",
        "timed_out",
        "action_required",
        "stale",
    }
)
# GitHub gives 404 both for what's absent and for what the token can't see.
NOT_FOUND: Final = 404


def object_from(reply: Reply) -> dict[str, object]:
    """The JSON object in a 200 reply."""
    if reply.status != 200:
        if reply.status == NOT_FOUND:
            raise CouldntCheck(
                "GitHub answered 404, which it gives both for what's absent and for what the "
                "token can't see"
            )
        raise CouldntCheck(f"GitHub answered {reply.status}")
    try:
        body = json.loads(reply.body, parse_constant=_refuse_constant)
    except ValueError:
        # Not swallowed: a body that isn't JSON is couldn't check, with this reason.
        raise CouldntCheck("GitHub's reply isn't JSON") from None
    if not isinstance(body, dict):
        raise CouldntCheck("GitHub's reply isn't a JSON object")
    return body


def _refuse_constant(constant: str) -> object:
    raise ValueError(f"{constant} isn't a JSON number")


def field(body: object, key: str) -> object:
    if not isinstance(body, dict) or key not in body:
        raise CouldntCheck(f"GitHub's reply has no {key}")
    return body[key]


def text(body: object, key: str) -> str:
    value = field(body, key)
    if not isinstance(value, str) or not value:
        raise CouldntCheck(f"GitHub's {key} isn't text")
    return value


def flag(body: object, key: str) -> bool:
    value = field(body, key)
    if not isinstance(value, bool):
        raise CouldntCheck(f"GitHub's {key} isn't true or false")
    return value


def whole_number(body: object, key: str) -> int:
    value = field(body, key)
    if type(value) is not int or value < 0:
        raise CouldntCheck(f"GitHub's {key} isn't a whole number")
    return value


def commit(body: object, key: str) -> str:
    value = field(body, key)
    if not isinstance(value, str) or COMMIT.fullmatch(value) is None:
        raise CouldntCheck(f"GitHub's {key} isn't a commit")
    return value


def one_of(body: object, key: str, allowed: frozenset[str]) -> str:
    value = field(body, key)
    if not isinstance(value, str) or value not in allowed:
        raise CouldntCheck(f"GitHub's {key} isn't one it documents")
    return value


def items(body: object, key: str) -> list[object]:
    value = field(body, key)
    if not isinstance(value, list):
        raise CouldntCheck(f"GitHub's {key} isn't a list")
    return value


def status_and_conclusion(run: object) -> tuple[str, str | None]:
    """A run's status, and its conclusion: one GitHub documents once it's completed, else none."""
    status = one_of(run, "status", STATUSES)
    if status == "completed":
        return status, one_of(run, "conclusion", CONCLUSIONS)
    if field(run, "conclusion") is not None:
        raise CouldntCheck("GitHub gives a conclusion for a run that isn't completed")
    return status, None
