"""Checks on what GitHub returns, before any of it is used (rule 30).

Each raises `CouldntCheck` with a reason that names the field, never GitHub's own text. A value
outside GitHub's documented set is unknown, and an unknown value is never read as a default.
"""

from typing import Final

from sds.checks.json_object import object_from as _json_object_from
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import CouldntCheck, is_http_status
from sds.modules.github.repository import COMMIT
from sds.modules.github.write_answers import GITHUBS_REASON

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
    _check_200(reply)
    body = _json_object_from(reply.body)
    if body is None:
        raise CouldntCheck("GitHub's reply isn't a JSON object")
    return body


def list_from(reply: Reply) -> list[object]:
    """The JSON list in a 200 reply. It's read as the one object `{"items": <body>}`, so the same
    strict read `object_from` gives reads it: each key named once, and no constant JSON doesn't
    have. A body that isn't one list reads as an object of other keys, or as none."""
    _check_200(reply)
    body = _json_object_from(b'{"items":' + reply.body + b"}")
    if body is None or set(body) != {"items"}:
        raise CouldntCheck("GitHub's reply isn't a JSON list")
    return items(body, "items")


def _check_200(reply: Reply) -> None:
    if reply.status == 200:
        return
    if reply.status == NOT_FOUND:
        raise CouldntCheck(
            "GitHub answered 404, which it gives both for what's absent and for what the token "
            "can't see",
            status=NOT_FOUND,
        )
    status = reply.status if is_http_status(reply.status) else None
    raise CouldntCheck(f"GitHub answered {reply.status}", status=status)


def githubs_reason(reply: Reply) -> str | None:
    """GitHub's `message` in a reply of any status, if it's short plain text; else None."""
    body = _json_object_from(reply.body)
    message = body.get("message") if body is not None else None
    if isinstance(message, str) and GITHUBS_REASON.fullmatch(message):
        return message
    return None


def created(reply: Reply) -> dict[str, object]:
    """The JSON object in a create's reply, whose 201 the caller has checked. `object_from` reads
    a 200's, so the body is handed to it as one."""
    return object_from(Reply(200, reply.body))


def the_commit(reply: Reply, sha: str) -> dict[str, object]:
    """GitHub's Git database commit `sha`, once the reply names that commit."""
    body = object_from(reply)
    if commit(body, "sha") != sha:
        raise CouldntCheck("GitHub's reply names another commit")
    return body


def tree_and_parents(body: dict[str, object]) -> tuple[str, tuple[str, ...]]:
    """The tree a Git database commit's `body` names, and its parents, in order."""
    tree = commit(field(body, "tree"), "sha")
    return tree, tuple(commit(parent, "sha") for parent in items(body, "parents"))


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
