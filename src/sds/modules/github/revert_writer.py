"""The GitHub revert writer: one rollback's revert commit, on a branch of its own (D-154).

The work names the merged commit, the commit before the merge, its first parent, and the branch the
revert is written on, one `branch_writer.revert_branch` names. The writer, never a model, reads the
repository's node id and default branch in one GraphQL query, and both commits; it refuses, writing
nothing, unless the merged commit's first parent is the commit before the merge. Then it reads the
rollback's branch. Not there, it reads the default branch's head, and, only while that's the merged
commit, creates one commit whose tree is the tree of the commit before the merge, read, never
built, with the merged commit its one parent, and makes the branch at it with one `updateRefs`,
`beforeOid` Git's value for no commit, so GitHub makes it only while no such branch is there. A
default branch at any other commit is refused, moved. A rollback's branch that already holds a
commit of that tree, with the merged commit its one parent, is already there; one that holds
anything else is taken, and refused.

It never moves the default branch: the revert's commit waits there for the required checks, and the
put (`writer`) moves the default branch to it, through a pull request where one is required.

The `updateRefs` is sent once in a run, never again (rule 21). When GitHub refuses it, or its
outcome isn't known, the branch is read once: the revert commit there is done; no branch there is
GitHub's refusal, or couldn't check when the outcome isn't known; any other head is judged as
before the write. A commit made in a run whose branch wasn't made is left for GitHub to drop.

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
from sds.modules.github.branch_deleter import an_sds_branch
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
IS_THE_DEFAULT: Final = "the rollback's branch is the repository's default branch"
NOT_THE_MERGE: Final = "the merged commit's first parent isn't the commit the work names"
CREATE_REFUSED: Final = "GitHub refused the revert commit for its own reason"
BRANCH_REFUSED: Final = "GitHub refused the rollback's branch for its own reason"
SAID_ISNT_THERE: Final = "GitHub said the rollback's branch isn't there"
NOT_A_NEW_COMMIT: Final = "GitHub's revert commit isn't a new commit"
NOT_SENT_AGAIN: Final = "The branch's create wasn't sent again"
# What a create not done says, in fixed words, for each outcome GitHub gave.
SAID: Final = {Outcome.REFUSED: BRANCH_REFUSED, Outcome.SAID_GONE: SAID_ISNT_THERE}


@dataclass(frozen=True)
class Rollback:
    """What one rollback names: the work, the merged commit, the commit before the merge, and the
    branch the revert commit is written on."""

    work: str
    merged: str
    before: str
    branch: str

    def __post_init__(self) -> None:
        check_text(self.work, "a work's id")
        a_commit(self.merged)
        a_commit(self.before)
        an_sds_branch(self.branch)
        if self.merged == self.before:
            raise ValueError("the merged commit and the commit before it are two commits")

    @property
    def message(self) -> str:
        """The revert commit's message."""
        return (
            f"Roll back {self.merged}\n\nSDS rolled back the merge {self.merged} for the work "
            f"{self.work}. This commit's files are those of {self.before}, the commit before it."
        )


def asked_to_revert(repository: Repository, rollback: Rollback) -> str:
    """What the rollback says it will write, before it does (rule 25)."""
    return (
        f"in {repository.owner}/{repository.name}, write the revert of {rollback.merged} on the "
        f"branch {rollback.branch}: one commit on {rollback.merged} whose files are those of "
        f"{rollback.before}, only while the default branch's head is {rollback.merged}"
    )


def new_commit(rollback: Rollback, tree: str) -> bytes:
    """The body of the one commit create: `tree`, with the merged commit its one parent."""
    body = {"message": rollback.message, "tree": a_commit(tree), "parents": [rollback.merged]}
    return compact_text(body).encode()


def new_branch(found: FoundRepository, rollback: Rollback, revert: str) -> bytes:
    """The body of the one `updateRefs`: the rollback's branch made at `revert`, only while there's
    no such branch, never forced. Never the default branch."""
    if rollback.branch == found.default_branch:
        raise ValueError(IS_THE_DEFAULT)
    if a_commit(revert) in {NO_COMMIT, rollback.merged, rollback.before}:
        raise ValueError(NOT_A_NEW_COMMIT)
    update = {
        "name": f"refs/heads/{rollback.branch}",
        "beforeOid": NO_COMMIT,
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
    """Allows the repository's read, both commits' reads, and the read of the rollback's branch;
    once the read has `found` the default branch, that branch's read; the read of the rollback's
    branch's `head`; the commit create of `tree`; and the one `updateRefs` to `revert`."""
    git = f"{repository.path}/git"
    requests: set[Request] = {
        ("POST", GRAPHQL, id_read(repository)),
        ("GET", f"{git}/commits/{rollback.merged}", None),
        ("GET", f"{git}/commits/{rollback.before}", None),
        ("GET", f"{git}/ref/heads/{rollback.branch}", None),
    }
    if found is not None and found.default_branch is not None:
        requests.add(("GET", f"{git}/ref/heads/{a_branch(found.default_branch)}", None))
    if head is not None:
        requests.add(("GET", f"{git}/commits/{a_commit(head)}", None))
    if tree is not None:
        requests.add(("POST", f"{git}/commits", new_commit(rollback, tree)))
    if found is not None and revert is not None:
        requests.add(("POST", GRAPHQL, new_branch(found, rollback, revert)))
    return ExactPermit(frozenset(requests))


@dataclass(frozen=True)
class _Run:
    """One rollback's own values, once the repository is read."""

    rollback: Rollback
    found: FoundRepository
    default: str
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

    def roll_back(self, rollback: Rollback) -> RevertAnswer:
        """Write `rollback`'s revert commit on its branch: one commit on the merged commit, whose
        files are those of the commit before the merge.

        Already there: the branch's head is a commit of that tree, with the merged commit its one
        parent.
        """
        if self._token.reveal() in rollback.message:
            raise ValueError("the work's id holds the token")
        asked = asked_to_revert(self._repository, rollback)
        try:
            found = self._found(rollback)
            if found.default_branch is None:
                raise CouldntCheck(NO_DEFAULT_BRANCH)
            if found.default_branch == rollback.branch:
                raise CouldntCheck(IS_THE_DEFAULT)
            return self._roll_back(_Run(rollback, found, found.default_branch, asked))
        except _GitHubRefused as refused:
            return self._refused(asked, Why.GITHUB, CREATE_REFUSED, refused.githubs_reason)
        except CouldntCheck as gap:
            # Not swallowed: a rollback that can't be read, or whose outcome can't be told, gives
            # couldn't check, with the reason.
            return self._couldnt(asked, str(gap))

    def _roll_back(self, this: _Run) -> RevertAnswer:
        rollback = this.rollback
        permit = self._permit(this)
        _, parents = replies.tree_and_parents(self._commit(rollback.merged, permit))
        if parents[:1] != (rollback.before,):
            return self._refused(this.asked, Why.NOT_THE_MERGE, NOT_THE_MERGE)
        tree, _ = replies.tree_and_parents(self._commit(rollback.before, permit))
        written = self._written(this, permit)
        if written is not None:
            return self._holds(this, written, tree)
        default = self._head(this.default, permit)
        if default != rollback.merged:
            moved = f"the default branch {this.default} is at {default}, not {rollback.merged}"
            return self._refused(this.asked, Why.BRANCH_MOVED, moved)
        return self._make_the_branch(this, tree, self._create(this, tree))

    def _written(self, this: _Run, permit: ExactPermit) -> str | None:
        """The head of the rollback's branch, or None when there's no such branch."""
        branch = this.rollback.branch
        reply = self._get(f"{self._git}/ref/heads/{branch}", permit)
        if reply.status == replies.NOT_FOUND:
            return None
        return ref_commit(replies.object_from(reply), branch)

    def _holds(self, this: _Run, head: str, tree: str, said: str = "") -> RevertAnswer:
        """The rollback's branch is at `head`: already there if that's a revert commit of `tree` on
        the merged commit; otherwise the branch is taken."""
        permit = self._permit(this, head=head)
        if replies.tree_and_parents(self._commit(head, permit)) == (tree, (this.rollback.merged,)):
            return RevertAnswer(this.asked, Revert.ALREADY_THERE, commit=head)
        taken = f"the branch {this.rollback.branch} holds {head}, which isn't the revert"
        return self._refused(this.asked, Why.TAKEN, f"{said}{taken}")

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

    def _make_the_branch(self, this: _Run, tree: str, revert: str) -> RevertAnswer:
        """The rollback's branch made at `revert`, sent once, then settled if it isn't known
        done."""
        permit = self._permit(this, tree=tree, revert=revert)
        body = new_branch(this.found, this.rollback, revert)
        update = update_outcome(lambda: self._post(permit, body))
        if update.outcome is Outcome.UPDATED:
            return RevertAnswer(this.asked, Revert.DONE, commit=revert, tree=tree)
        return self._settle(this, permit, tree, revert, update)

    def _settle(
        self, this: _Run, permit: ExactPermit, tree: str, revert: str, update: Update
    ) -> RevertAnswer:
        """A create not known to be done, settled by one read of the branch. Nothing is sent
        again."""
        said = SAID.get(update.outcome, update.gap)
        try:
            head = self._written(this, permit)
        except CouldntCheck as unread:
            # Not swallowed: the read's reason is given with couldn't check.
            return self._couldnt(
                this.asked,
                f"{said}, and the rollback's branch couldn't be read after it: {unread}. "
                f"{NOT_SENT_AGAIN}",
            )
        if head == revert:
            return RevertAnswer(this.asked, Revert.DONE, commit=revert, tree=tree)
        if head is not None:
            return self._holds(this, head, tree, f"{said}; ")
        if update.outcome is Outcome.UNKNOWN:
            return self._couldnt(
                this.asked, f"{said}, and the rollback's branch isn't there. {NOT_SENT_AGAIN}"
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

    def _head(self, branch: str, permit: ExactPermit) -> str:
        reply = self._get(f"{self._git}/ref/heads/{branch}", permit)
        return ref_commit(replies.object_from(reply), branch)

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
