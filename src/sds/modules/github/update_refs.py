"""GitHub's GraphQL `updateRefs`, and the repository's read it needs: one home for the module's
conditional ref updates, which the branch deleter and the revert writer share.

GitHub's REST ref update takes no condition. `updateRefs` does: each update names `beforeOid`, and
GitHub applies it only while the ref's head is that commit. The read gives the repository's node id,
which `updateRefs` takes, and its default branch, in one GraphQL query.

Nothing here sends a request or holds a permit. `update_outcome` is handed the one send, makes it
once, and reads what it gives: updated, refused, said gone, or unknown. Every reason is in fixed
words; GitHub's message is kept only as `githubs_reason`, once checked (rule 30).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Final

from sds.checks.json_text import compact_text
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.default_branch import a_default_branch
from sds.modules.github.repository import Repository
from sds.modules.github.write_answers import GITHUBS_REASON
from sds.modules.github.writer import REFUSALS

GRAPHQL: Final = "/graphql"
# Git's value for no commit: `updateRefs` deletes a ref it's given as `afterOid`.
NO_COMMIT: Final = "0" * 40
# A GraphQL node id: GitHub's are letters, digits, and base64's or URL-safe base64's marks.
NODE_ID: Final = re.compile(r"[A-Za-z0-9_=+/-]{1,200}")
# The type GitHub's GraphQL error gives for something that isn't there.
NOT_FOUND: Final = "NOT_FOUND"
REPOSITORY_QUERY: Final = (
    "query($owner: String!, $name: String!) "
    "{ repository(owner: $owner, name: $name) { id defaultBranchRef { name } } }"
)
UPDATE_MUTATION: Final = (
    "mutation($input: UpdateRefsInput!) { updateRefs(input: $input) { clientMutationId } }"
)


@dataclass(frozen=True)
class FoundRepository:
    """What the repository's read gave: its node id, and its default branch, if it has one."""

    node_id: str
    default_branch: str | None


def id_read(repository: Repository) -> bytes:
    """The body of the repository's GraphQL read."""
    variables = {"owner": repository.owner, "name": repository.name}
    return compact_text({"query": REPOSITORY_QUERY, "variables": variables}).encode()


def found_repository(reply: Reply, token: SecretValue) -> FoundRepository:
    """What GitHub's reply to `id_read` gives: an id that never holds the token."""
    body = replies.object_from(reply)
    if "errors" in body:
        raise CouldntCheck("GitHub's reply to the repository's read gives errors")
    repository = replies.field(replies.field(body, "data"), "repository")
    node_id = replies.text(repository, "id")
    if NODE_ID.fullmatch(node_id) is None or token.reveal() in node_id:
        raise CouldntCheck("GitHub's id isn't a node's id")
    ref = replies.field(repository, "defaultBranchRef")
    default = None if ref is None else a_default_branch(replies.text(ref, "name"))
    return FoundRepository(node_id, default)


def update_refs_body(node_id: str, update: dict[str, object]) -> bytes:
    """The body of one `updateRefs` with the one ref update `update`."""
    variables = {"input": {"repositoryId": node_id, "refUpdates": [update]}}
    return compact_text({"query": UPDATE_MUTATION, "variables": variables}).encode()


class Outcome(Enum):
    UPDATED = "updated"
    REFUSED = "refused for GitHub's own reason"
    SAID_GONE = "GitHub said the ref isn't there"
    UNKNOWN = "not known"


@dataclass(frozen=True)
class Update:
    """What one `updateRefs` gave. `gap` says, in fixed words, why an outcome isn't known;
    `githubs_reason` is GitHub's message for a refusal, when it's short plain text."""

    outcome: Outcome
    gap: str = ""
    githubs_reason: str | None = None


def update_outcome(post: Callable[[], Reply]) -> Update:
    """`updateRefs`'s outcome, sent once by `post`, which raises `CouldntCheck` on no answer."""
    try:
        reply = post()
    except CouldntCheck as failure:
        # Not swallowed: no answer leaves the outcome unknown, for the caller's read to settle.
        return Update(Outcome.UNKNOWN, str(failure))
    if reply.status in REFUSALS:
        return Update(Outcome.REFUSED, githubs_reason=replies.githubs_reason(reply))
    if reply.status != 200:
        return Update(Outcome.UNKNOWN, f"GitHub answered {reply.status}")
    try:
        return _read_update(reply)
    except CouldntCheck as wrong:
        # Not swallowed: a reply of the wrong shape leaves the outcome unknown, for the caller's
        # read to settle.
        return Update(Outcome.UNKNOWN, str(wrong))


def _read_update(reply: Reply) -> Update:
    """The outcome a 200 reply to `updateRefs` gives: updated, or refused, by whether it holds
    errors. Every error of GitHub's type `NOT_FOUND` says the ref isn't there. A reply that gives
    both an update and errors leaves the outcome unknown."""
    body = replies.object_from(reply)
    data = body.get("data")
    done = isinstance(data, dict) and isinstance(data.get("updateRefs"), dict)
    if "errors" not in body:
        if not done:
            raise CouldntCheck("GitHub's updateRefs isn't an object")
        return Update(Outcome.UPDATED)
    if done:
        raise CouldntCheck("GitHub's reply gives both an update and errors")
    errors = replies.items(body, "errors")
    if not errors:
        raise CouldntCheck("GitHub's errors are an empty list")
    kinds = {_error_type(error) for error in errors}
    outcome = Outcome.SAID_GONE if kinds == {NOT_FOUND} else Outcome.REFUSED
    return Update(outcome, githubs_reason=_first_message(errors))


def _error_type(error: object) -> str | None:
    """A GraphQL error's `type`, which GitHub may leave out."""
    if not isinstance(error, dict):
        raise CouldntCheck("GitHub's error isn't an object")
    kind = error.get("type")
    if kind is not None and not isinstance(kind, str):
        raise CouldntCheck("GitHub's error type isn't text")
    return kind


def _first_message(errors: list[object]) -> str | None:
    """The first of GitHub's error messages that's short plain text, if any. `_error_type` has
    checked that each error is an object."""
    messages = (error.get("message") for error in errors if isinstance(error, dict))
    return next(
        (each for each in messages if isinstance(each, str) and GITHUBS_REASON.fullmatch(each)),
        None,
    )
