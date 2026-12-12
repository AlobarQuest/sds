"""The GitHub revert writer: one rollback, a revert commit on the default branch (D-154).

The work names the merged commit and the commit before the merge, its first parent. The writer,
never a model, reads the repository's node id and default branch in one GraphQL query, the branch's
head, and both commits; it refuses, writing nothing, unless the merged commit's first parent is the
commit before the merge. While the head is the merged commit, it creates one commit whose tree is
the tree of the commit before the merge, read, never built, with the merged commit its one parent,
and moves the default branch to it with one `updateRefs`, `beforeOid` the merged commit and `force`
false, so GitHub moves it only while its head is still the merged commit. A head that's already a
commit of that tree, with the merged commit its one parent, is already there. Any other head is
refused, the branch moved. Watch and report asks it after a failed health read, and raises its
refusals by name: stuck work there isn't built yet. No pull request is opened: a branch that
requires one refuses the move, for GitHub's own reason, as it would refuse any merge.

The move is sent once in a run, never again (rule 21). When GitHub refuses it, or its outcome isn't
known, the branch is read once: the revert commit there is done; the merged commit there is
GitHub's refusal, or couldn't check when the outcome isn't known; any other head is judged as
before the move. A commit made in a run whose move didn't land is left for GitHub to drop.

Its permit names each exact request, by method, path, and body, for its one repository (rule 25),
each once what it needs has been read. The token goes only into the Authorization header, and is
scrubbed from every reason (rule 23); a work's id that holds it is refused before anything is sent.
What GitHub returns is checked before it's used (rule 30).
"""

from dataclasses import dataclass
from typing import Final

from sds.checks.json_text import compact_text
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, Reply, seconds
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_writer import CREATED
from sds.modules.github.default_branch import HOLDS_THE_TOKEN, ref_commit
from sds.modules.github.repository import (
    API_HOST,
    ExactPermit,
    Repository,
    Request,
    a_branch,
    a_commit,
)
from sds.modules.github.revert_answers import Revert, RevertAnswer, Why
from sds.modules.github.update_refs import (
    GRAPHQL,
    NO_COMMIT,
    FoundRepository,
    Outcome,
    Update,
    found_repository,
    id_read,
    update_outcome,
    update_refs_body,
)
from sds.modules.github.writer import REFUSALS, WRITE_HEADERS, WRITER_HEADERS
from sds.propose.what_it_may_touch import check_text

NO_DEFAULT_BRANCH: Final = "the repository has no default branch"
NOT_THE_MERGE: Final = "the merged commit's first parent isn't the commit the work names"
CREATE_REFUSED: Final = "GitHub refused the revert commit for its own reason"
MOVE_REFUSED: Final = "GitHub refused the move of the default branch for its own reason"
SAID_ISNT_THERE: Final = "GitHub said the default branch isn't there"
NOT_A_NEW_COMMIT: Final = "GitHub's revert commit isn't a new commit"
NOT_SENT_AGAIN: Final = "The move wasn't sent again"
# What a move not done says, in fixed words, for each outcome GitHub gave.
SAID: Final = {Outcome.REFUSED: MOVE_REFUSED, Outcome.SAID_GONE: SAID_ISNT_THERE}


@dataclass(frozen=True)
class Rollback:
    """What one rollback names: the work, the merged commit, and the commit before the merge."""

    work: str
    merged: str
    before: str

    def __post_init__(self) -> None:
        check_text(self.work, "a work's id")
        a_commit(self.merged)
        a_commit(self.before)
        if self.merged == self.before:
            raise ValueError("the merged commit and the commit before it are two commits")

    @property
    def message(self) -> str:
        """The revert commit's message."""
        return (
            f"Roll back {self.merged}\n\nSDS rolled back the merge {self.merged} for the work "
            f"{self.work}. This commit's files are those of {self.before}, the commit before it."
        )


def asked_to_revert(repository: Repository, rollback: Rollback, branch: str | None = None) -> str:
    """What the rollback says it will write, before it does (rule 25)."""
    on = "the default branch" if branch is None else f"the default branch {a_branch(branch)}"
    return (
        f"in {repository.owner}/{repository.name}, roll {on} back from {rollback.merged}: one "
        f"commit on {rollback.merged} whose files are those of {rollback.before}, and the branch "
        f"moved to it only while its head is {rollback.merged}"
    )


def new_commit(rollback: Rollback, tree: str) -> bytes:
    """The body of the one commit create: `tree`, with the merged commit its one parent."""
    body = {"message": rollback.message, "tree": a_commit(tree), "parents": [rollback.merged]}
    return compact_text(body).encode()


def move(found: FoundRepository, rollback: Rollback, revert: str) -> bytes:
    """The body of the one `updateRefs`: the default branch moved from the merged commit to
    `revert` only while its head is the merged commit, never forced."""
    if found.default_branch is None:
        raise ValueError(NO_DEFAULT_BRANCH)
    if a_commit(revert) in {NO_COMMIT, rollback.merged, rollback.before}:
        raise ValueError(NOT_A_NEW_COMMIT)
    update = {
        "name": f"refs/heads/{a_branch(found.default_branch)}",
        "beforeOid": rollback.merged,
        "afterOid": revert,
        "force": False,
    }
    return update_refs_body(found.node_id, update)


def permit_for_revert(
    repository: Repository,
    rollback: Rollback,
    *,
    found: FoundRepository | None = None,
    head: str | None = None,
    tree: str | None = None,
    revert: str | None = None,
) -> ExactPermit:
    """Allows the repository's read and both commits' reads; once the read has `found` the default
    branch, the branch's read; the read of its `head`; the commit create of `tree`; and the one
    `updateRefs` to `revert`."""
    git = f"{repository.path}/git"
    requests: set[Request] = {
        ("POST", GRAPHQL, id_read(repository)),
        ("GET", f"{git}/commits/{rollback.merged}", None),
        ("GET", f"{git}/commits/{rollback.before}", None),
    }
    branch = None if found is None else found.default_branch
    if branch is not None:
        requests.add(("GET", f"{git}/ref/heads/{a_branch(branch)}", None))
    if head is not None:
        requests.add(("GET", f"{git}/commits/{a_commit(head)}", None))
    if tree is not None:
        requests.add(("POST", f"{git}/commits", new_commit(rollback, tree)))
    if found is not None and branch is not None and revert is not None:
        requests.add(("POST", GRAPHQL, move(found, rollback, revert)))
    return ExactPermit(frozenset(requests))


@dataclass(frozen=True)
class _Run:
    """One rollback's own values, once the repository is read."""

    rollback: Rollback
    found: FoundRepository
    branch: str
    asked: str


class _GitHubRefused(Exception):
    """GitHub refused the commit create; nothing after it is sent."""

    def __init__(self, githubs_reason: str | None) -> None:
        super().__init__(CREATE_REFUSED)
        self.githubs_reason = githubs_reason


class GitHubRevertWriter:
    def __init__(
        self, repository: Repository, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(repository, Repository) or not isinstance(token, SecretValue):
            raise ValueError(
                "a revert writer takes one repository and its token as a secret's value"
            )
        self._repository = repository
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._git = f"{repository.path}/git"

    def __repr__(self) -> str:
        return f"GitHubRevertWriter({self._repository.owner}/{self._repository.name})"

    def roll_back(self, work: str, merged: str, before: str) -> RevertAnswer:
        """Roll the default branch back from the merged commit `merged`, for the work `work`: one
        commit whose files are those of `before`, the merged commit's first parent.

        Already there: the branch's head is a commit of `before`'s tree, with `merged` its one
        parent.
        """
        rollback = Rollback(work, merged, before)
        if self._token.reveal() in rollback.message:
            raise ValueError("the work's id holds the token")
        asked = asked_to_revert(self._repository, rollback)
        try:
            found = self._found(rollback)
        except CouldntCheck as gap:
            # Not swallowed: a repository that can't be read gives couldn't check, the fourth
            # answer, with the reason, and nothing that writes is sent.
            return self._couldnt(asked, str(gap))
        if found.default_branch is None:
            return self._couldnt(asked, NO_DEFAULT_BRANCH)
        branch = found.default_branch
        this = _Run(rollback, found, branch, asked_to_revert(self._repository, rollback, branch))
        try:
            return self._roll_back(this)
        except _GitHubRefused as refused:
            return self._refused(this.asked, Why.GITHUB, CREATE_REFUSED, refused.githubs_reason)
        except CouldntCheck as gap:
            # Not swallowed: a rollback whose outcome can't be told gives couldn't check, with the
            # reason.
            return self._couldnt(this.asked, str(gap))

    def _roll_back(self, this: _Run) -> RevertAnswer:
        rollback = this.rollback
        permit = self._permit(this)
        head = self._head(this, permit)
        _, parents = replies.tree_and_parents(self._commit(rollback.merged, permit))
        if parents[:1] != (rollback.before,):
            return self._refused(this.asked, Why.NOT_THE_MERGE, NOT_THE_MERGE)
        tree, _ = replies.tree_and_parents(self._commit(rollback.before, permit))
        if head != rollback.merged:
            return self._elsewhere(this, head, tree)
        revert = self._create(this, tree)
        return self._move(this, tree, revert)

    def _elsewhere(self, this: _Run, head: str, tree: str, said: str = "") -> RevertAnswer:
        """The branch's `head` isn't the merged commit: already there if it's a revert commit of
        `tree` on the merged commit; otherwise the branch moved."""
        permit = self._permit(this, head=head)
        if replies.tree_and_parents(self._commit(head, permit)) == (tree, (this.rollback.merged,)):
            return RevertAnswer(this.asked, Revert.ALREADY_THERE, commit=head)
        moved = f"the default branch {this.branch} is at {head}, not {this.rollback.merged}"
        return self._refused(this.asked, Why.BRANCH_MOVED, f"{said}{moved}")

    def _create(self, this: _Run, tree: str) -> str:
        """The revert commit, created once: `tree`, with the merged commit its one parent."""
        rollback = this.rollback
        permit = self._permit(this, tree=tree)
        try:
            reply = self._send("POST", f"{self._git}/commits", permit, new_commit(rollback, tree))
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None
        if reply.status in REFUSALS:
            raise _GitHubRefused(replies.githubs_reason(reply))
        if reply.status != CREATED:
            raise CouldntCheck(f"GitHub answered {reply.status}")
        made = replies.created(reply)
        if replies.tree_and_parents(made) != (tree, (rollback.merged,)):
            raise CouldntCheck("GitHub's commit names another tree or parent than it was given")
        revert = replies.commit(made, "sha")
        if revert in {NO_COMMIT, rollback.merged, rollback.before}:
            raise CouldntCheck(NOT_A_NEW_COMMIT)
        return revert

    def _move(self, this: _Run, tree: str, revert: str) -> RevertAnswer:
        """The default branch moved to `revert`, sent once, then settled if it isn't known done."""
        permit = self._permit(this, tree=tree, revert=revert)
        body = move(this.found, this.rollback, revert)
        update = update_outcome(lambda: self._post(permit, body))
        if update.outcome is Outcome.UPDATED:
            return RevertAnswer(this.asked, Revert.DONE, commit=revert, tree=tree)
        return self._settle(this, permit, tree, revert, update)

    def _settle(
        self, this: _Run, permit: ExactPermit, tree: str, revert: str, update: Update
    ) -> RevertAnswer:
        """A move not known to be done, settled by one read of the branch. Nothing is sent
        again."""
        said = SAID.get(update.outcome, update.gap)
        try:
            head = self._head(this, permit)
        except CouldntCheck as unread:
            # Not swallowed: the read's reason is given with couldn't check.
            return self._couldnt(
                this.asked,
                f"{said}, and the default branch couldn't be read after it: {unread}. "
                f"{NOT_SENT_AGAIN}",
            )
        if head == revert:
            return RevertAnswer(this.asked, Revert.DONE, commit=revert, tree=tree)
        if head != this.rollback.merged:
            return self._elsewhere(this, head, tree, f"{said}; ")
        if update.outcome is Outcome.UNKNOWN:
            return self._couldnt(
                this.asked,
                f"{said}, and the default branch is still at the merged commit. {NOT_SENT_AGAIN}",
            )
        return self._refused(this.asked, Why.GITHUB, said, update.githubs_reason)

    def _permit(self, this: _Run, **stage: str) -> ExactPermit:
        return permit_for_revert(self._repository, this.rollback, found=this.found, **stage)

    def _found(self, rollback: Rollback) -> FoundRepository:
        permit = permit_for_revert(self._repository, rollback)
        found = found_repository(self._post(permit, id_read(self._repository)), self._token)
        branch = found.default_branch
        if branch is not None and self._scrubbed(branch) != branch:
            raise CouldntCheck(HOLDS_THE_TOKEN)
        return found

    def _head(self, this: _Run, permit: ExactPermit) -> str:
        reply = self._get(f"{self._git}/ref/heads/{this.branch}", permit)
        return ref_commit(replies.object_from(reply), this.branch)

    def _commit(self, sha: str, permit: ExactPermit) -> dict[str, object]:
        return replies.the_commit(self._get(f"{self._git}/commits/{sha}", permit), sha)

    def _get(self, path: str, permit: ExactPermit) -> Reply:
        try:
            return self._send("GET", path, permit, None)
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None

    def _post(self, permit: ExactPermit, body: bytes) -> Reply:
        try:
            return self._send("POST", GRAPHQL, permit, body)
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None

    def _send(self, method: str, path: str, permit: ExactPermit, body: bytes | None) -> Reply:
        if not permit.allows(method, path, body):
            raise Refused("the rollback's permit doesn't name this request")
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

    def _refused(
        self, asked: str, why: Why, reason: str, message: str | None = None
    ) -> RevertAnswer:
        """A refusal. GitHub's `message`, if any, is given as GitHub's reason only when the token
        scrubbed from it changes nothing."""
        githubs_reason = (
            message if message is not None and self._scrubbed(message) == message else None
        )
        return RevertAnswer(
            asked,
            Revert.REFUSED,
            why=why,
            reason=self._scrubbed(reason),
            githubs_reason=githubs_reason,
        )

    def _couldnt(self, asked: str, reason: str) -> RevertAnswer:
        return RevertAnswer(asked, Revert.COULDNT_CHECK, reason=self._scrubbed(reason))

    def _scrubbed(self, text: str) -> str:
        return scrub(text, [self._token])
