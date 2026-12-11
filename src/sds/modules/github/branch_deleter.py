"""The GitHub branch deleter: one delete, a round's branch, only while its head is SDS's commit.

The branch is one `branch_writer.round_branch` names. GitHub's REST delete of a ref takes no
condition, so a read before it leaves a moment in which the branch could move. GitHub's GraphQL
`updateRefs` does take one: it reads the repository's node id, with its default branch, in one
GraphQL query, then sends one `updateRefs` whose one update names `refs/heads/<branch>`, with
`beforeOid` SDS's commit, `afterOid` forty zeros, which deletes, and `force` false. GitHub applies
it only while the branch's head is that commit. It never sends a REST DELETE.

`updateRefs` is sent once in a run, never again (rule 21). When GitHub refuses it, or its outcome
isn't known, the branch is read once: a head other than SDS's commit is left; SDS's commit still
there is couldn't check; no branch is already gone, but only when the outcome isn't known or every
error GitHub gave is of its type `NOT_FOUND`. A refusal for any other reason, with no branch, is
couldn't check: whether it was ever there can't be told.

Its permit names each exact request, by method, path, and body, for its one repository (rule 25):
`updateRefs` only once the read has given the repository's id, and never for its default branch.
The token goes only into the Authorization header, and is scrubbed from every reason (rule 23).
Every reason is in fixed words; none of GitHub's text reaches one. What GitHub returns is checked
before it's used (rule 30).
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Final

from sds.checks.json_text import compact_text
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, Reply, seconds
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_writer import WORK_DIGITS
from sds.modules.github.default_branch import a_default_branch, ref_commit
from sds.modules.github.repository import API_HOST, Repository, a_branch, a_commit
from sds.modules.github.writer import REFUSALS, WRITE_HEADERS, WRITER_HEADERS

GRAPHQL: Final = "/graphql"
# Git's value for no commit: `updateRefs` deletes a ref it's given as `afterOid`.
NO_COMMIT: Final = "0" * 40
# The only names `round_branch` gives.
ROUND_BRANCH: Final = re.compile(rf"sds/[0-9a-f]{{{WORK_DIGITS}}}/round-[1-9][0-9]*")
# A GraphQL node id: GitHub's are letters, digits, and base64's or URL-safe base64's marks.
NODE_ID: Final = re.compile(r"[A-Za-z0-9_=+/-]{1,200}")
# The type GitHub's GraphQL error gives for something that isn't there.
NOT_FOUND: Final = "NOT_FOUND"
REPOSITORY_QUERY: Final = (
    "query($owner: String!, $name: String!) "
    "{ repository(owner: $owner, name: $name) { id defaultBranchRef { name } } }"
)
DELETE_MUTATION: Final = (
    "mutation($input: UpdateRefsInput!) { updateRefs(input: $input) { clientMutationId } }"
)

DEFAULT_BRANCH: Final = "the branch is the repository's default branch, which is never deleted"
OWN_REASON: Final = "GitHub refused the delete for its own reason"
SAID_ISNT_THERE: Final = "GitHub said the branch isn't there"
NOT_SENT_AGAIN: Final = "The delete wasn't sent again"


def a_round_branch(branch: object) -> str:
    """`branch`, if it's a name `round_branch` gives."""
    if not isinstance(branch, str) or ROUND_BRANCH.fullmatch(branch) is None:
        raise ValueError("a round's branch is sds/<the work's fingerprint>/round-<round>")
    return a_branch(branch)


def an_sds_commit(commit: object) -> str:
    """`commit`, if it's a commit SDS could have written: never Git's value for no commit."""
    checked = a_commit(commit)
    if checked == NO_COMMIT:
        raise ValueError("SDS's commit is never Git's value for no commit")
    return checked


def asked_to_delete(branch: str, commit: str) -> str:
    """What the delete says it will delete, before it does (rule 25)."""
    return f"delete the branch {a_round_branch(branch)} at {an_sds_commit(commit)}"


@dataclass(frozen=True)
class FoundRepository:
    """What the repository's read gave: its node id, and its default branch, if it has one."""

    node_id: str
    default_branch: str | None


def id_read(repository: Repository) -> bytes:
    """The body of the repository's GraphQL read."""
    variables = {"owner": repository.owner, "name": repository.name}
    return compact_text({"query": REPOSITORY_QUERY, "variables": variables}).encode()


def update_refs(node_id: str, branch: str, commit: str) -> bytes:
    """The body of the one `updateRefs`: the branch deleted only while its head is `commit`."""
    update = {
        "name": f"refs/heads/{a_round_branch(branch)}",
        "beforeOid": an_sds_commit(commit),
        "afterOid": NO_COMMIT,
        "force": False,
    }
    variables = {"input": {"repositoryId": node_id, "refUpdates": [update]}}
    return compact_text({"query": DELETE_MUTATION, "variables": variables}).encode()


type Request = tuple[str, str, bytes | None]


@dataclass(frozen=True)
class DeletePermit:
    """Each exact request the delete may send. Called as a `Permit`, with a method, a host, and a
    path, it allows only those; `allows` also judges the body."""

    requests: frozenset[Request]

    def __call__(self, method: str, host: str, path: str) -> bool:
        return host == API_HOST and any((method, path) == named[:2] for named in self.requests)

    def allows(self, method: str, path: str, body: bytes | None) -> bool:
        return (method, path, body) in self.requests


def permit_for_delete(
    repository: Repository, branch: str, commit: str, *, found: FoundRepository | None = None
) -> DeletePermit:
    """Allows the repository's read, and the branch's, and once the read has `found` the
    repository, the one `updateRefs` for `branch` at `commit`, unless it's the default branch."""
    requests: set[Request] = {
        ("POST", GRAPHQL, id_read(repository)),
        ("GET", f"{repository.path}/git/ref/heads/{a_round_branch(branch)}", None),
    }
    if found is not None and found.default_branch != branch:
        requests.add(("POST", GRAPHQL, update_refs(found.node_id, branch, commit)))
    return DeletePermit(frozenset(requests))


class _Outcome(Enum):
    DELETED = "deleted"
    REFUSED = "refused for GitHub's own reason"
    SAID_GONE = "GitHub said the branch isn't there"
    UNKNOWN = "not known"


@dataclass(frozen=True)
class _Delete:
    """One delete's own values, once checked."""

    asked: str
    branch: str
    commit: str


class GitHubBranchDeleter:
    def __init__(
        self, repository: Repository, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(repository, Repository) or not isinstance(token, SecretValue):
            raise ValueError(
                "a branch deleter takes one repository and its token as a secret's value"
            )
        self._repository = repository
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def __repr__(self) -> str:
        return f"GitHubBranchDeleter({self._repository.owner}/{self._repository.name})"

    def delete_branch(self, branch: str, commit: str) -> DeleteAnswer:
        """Delete the round's branch `branch`, only while its head is SDS's commit `commit`.

        Already gone: no such branch is there. Left: its head is another commit.
        """
        this = _Delete(asked_to_delete(branch, commit), branch, commit)
        try:
            found = self._found(permit_for_delete(self._repository, branch, commit))
        except CouldntCheck as gap:
            # Not swallowed: a repository that can't be read gives couldn't check, the fourth
            # answer, with the reason, and nothing that deletes is sent.
            return self._couldnt(this, str(gap))
        permit = permit_for_delete(self._repository, branch, commit, found=found)
        update = update_refs(found.node_id, branch, commit)
        if not permit.allows("POST", GRAPHQL, update):
            return self._couldnt(this, DEFAULT_BRANCH)
        outcome, said = self._update(permit, update)
        if outcome is _Outcome.DELETED:
            return DeleteAnswer(this.asked, BranchDelete.DELETED)
        return self._settle(this, permit, outcome, said)

    def _found(self, permit: DeletePermit) -> FoundRepository:
        reply = self._post(permit, id_read(self._repository))
        body = replies.object_from(reply)
        if "errors" in body:
            raise CouldntCheck("GitHub's reply to the repository's read gives errors")
        repository = replies.field(replies.field(body, "data"), "repository")
        node_id = replies.text(repository, "id")
        if NODE_ID.fullmatch(node_id) is None or self._token.reveal() in node_id:
            raise CouldntCheck("GitHub's id isn't a node's id")
        ref = replies.field(repository, "defaultBranchRef")
        default = None if ref is None else a_default_branch(replies.text(ref, "name"))
        return FoundRepository(node_id, default)

    def _update(self, permit: DeletePermit, update: bytes) -> tuple[_Outcome, str]:
        """`updateRefs`'s outcome, sent once, and what it says, in fixed words."""
        try:
            reply = self._post(permit, update)
        except CouldntCheck as failure:
            # Not swallowed: no answer leaves the outcome unknown, and `_settle` reads the branch.
            return _Outcome.UNKNOWN, str(failure)
        if reply.status in REFUSALS:
            return _Outcome.REFUSED, OWN_REASON
        if reply.status != 200:
            return _Outcome.UNKNOWN, f"GitHub answered {reply.status}"
        try:
            return _read_update(reply)
        except CouldntCheck as wrong:
            # Not swallowed: a reply of the wrong shape leaves the outcome unknown, so `_settle`
            # reads the branch.
            return _Outcome.UNKNOWN, str(wrong)

    def _settle(
        self, this: _Delete, permit: DeletePermit, outcome: _Outcome, said: str
    ) -> DeleteAnswer:
        """A delete not known to be done, settled by one read of the branch. Nothing is sent
        again."""
        try:
            head = self._head(this.branch, permit)
        except CouldntCheck as unread:
            # Not swallowed: the read's reason is given with couldn't check.
            return self._couldnt(
                this,
                f"{said}, and the branch couldn't be read after it: {unread}. {NOT_SENT_AGAIN}",
            )
        if head is None and outcome in {_Outcome.UNKNOWN, _Outcome.SAID_GONE}:
            return DeleteAnswer(this.asked, BranchDelete.ALREADY_GONE)
        if head is None:
            gone = "the branch isn't there, or the token can't see it"
            return self._couldnt(this, f"{said}, and {gone}. {NOT_SENT_AGAIN}")
        if head != this.commit:
            return DeleteAnswer(this.asked, BranchDelete.LEFT, head=head)
        return self._couldnt(
            this, f"{said}, and the branch still holds SDS's commit. {NOT_SENT_AGAIN}"
        )

    def _head(self, branch: str, permit: DeletePermit) -> str | None:
        """The branch's head, or None when it isn't there."""
        try:
            reply = self._send(
                "GET", f"{self._repository.path}/git/ref/heads/{branch}", permit, None
            )
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None
        if reply.status == replies.NOT_FOUND:
            return None
        return ref_commit(replies.object_from(reply), branch)

    def _post(self, permit: DeletePermit, body: bytes) -> Reply:
        try:
            return self._send("POST", GRAPHQL, permit, body)
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None

    def _send(self, method: str, path: str, permit: DeletePermit, body: bytes | None) -> Reply:
        if not permit.allows(method, path, body):
            raise Refused("the delete's permit doesn't name this request")
        return self._outbound.send(
            method,
            API_HOST,
            path,
            query=(),
            headers=WRITER_HEADERS if body is None else WRITE_HEADERS,
            permit=permit,
            credential=self._token,
            body=body,
            timeout=self._timeout,
        )

    def _couldnt(self, this: _Delete, reason: str) -> DeleteAnswer:
        return DeleteAnswer(
            this.asked, BranchDelete.COULDNT_CHECK, reason=scrub(reason, [self._token])
        )


def _read_update(reply: Reply) -> tuple[_Outcome, str]:
    """The outcome a 200 reply to `updateRefs` gives: deleted, or refused, by whether it holds
    errors. Every error of GitHub's type `NOT_FOUND` says the branch isn't there. A reply that
    gives both an update and errors leaves the outcome unknown."""
    body = replies.object_from(reply)
    data = body.get("data")
    done = isinstance(data, dict) and isinstance(data.get("updateRefs"), dict)
    if "errors" not in body:
        if not done:
            raise CouldntCheck("GitHub's updateRefs isn't an object")
        return _Outcome.DELETED, ""
    if done:
        raise CouldntCheck("GitHub's reply gives both an update and errors")
    errors = replies.items(body, "errors")
    if not errors:
        raise CouldntCheck("GitHub's errors are an empty list")
    kinds = {_error_type(error) for error in errors}
    if kinds == {NOT_FOUND}:
        return _Outcome.SAID_GONE, SAID_ISNT_THERE
    return _Outcome.REFUSED, OWN_REASON


def _error_type(error: object) -> str | None:
    """A GraphQL error's `type`, which GitHub may leave out."""
    if not isinstance(error, dict):
        raise CouldntCheck("GitHub's error isn't an object")
    kind = error.get("type")
    if kind is not None and not isinstance(kind, str):
        raise CouldntCheck("GitHub's error type isn't text")
    return kind
