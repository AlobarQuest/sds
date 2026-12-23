"""The GitHub branch writer: one write, a round's candidate made one commit on a new branch.

`round_write.write_round_from_launch` calls `write_round`, with the files a launch read out. The
round's branch is named by `round_branch`, from the work's name outside the record and the round.
The write reads the base commit, for its tree; creates one blob for each file added or changed;
creates a tree on the base's tree, with each removed file an entry whose `sha` is null; creates one
commit of that tree, with the base as its one parent; and creates the branch's reference at that
commit. GitHub's docs don't give a removed file's entry its other fields, so it's sent with mode
`100644` and type `blob`. It never sends a PATCH or a DELETE, and never `force`: a branch is only
ever made, never moved.

Blobs and trees are content-addressed, so making them again does no harm. The reference request is
sent once, never again (rule 21). When GitHub refuses it, or its outcome isn't known, the branch
is read: a head commit of the tree just built, with the base as its one parent, is already there.
GitHub stamps each commit with its own date, so a second run's commit has another SHA, and only
its tree and parent are compared. A branch that holds anything else is taken, and refused. A
commit made in a run whose reference wasn't created is left for GitHub to drop.

Its permit names each exact request, for its one repository, built from the base and the branch,
and a commit's read only for the head the branch's read returned (rule 25). The reference request
names its branch in its body, built only from `round_branch`. The token goes only into the
Authorization header, and is scrubbed from every reason (rule 23). Input that holds it is refused
before anything is sent. What GitHub returns is checked before it's used (rule 30).
"""

import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Permit, Reply, seconds
from sds.identity_and_secrets.values import SecretValue, fingerprint_of, scrub
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_answers import BranchAnswer, BranchWrite, Why
from sds.modules.github.repository import API_HOST, Repository, a_branch, a_commit, a_count
from sds.modules.github.writer import REFUSALS, WRITE_HEADERS, WRITER_HEADERS, GitHubWriter
from sds.orchestrator.work_name import WorkName
from sds.propose.what_it_may_touch import check_path, check_text

# A regular file's modes: the only ones this write makes. Git's others are refused by name.
FILE_MODES: Final = frozenset({"100644", "100755"})
OTHER_MODES: Final = {"120000": "a symlink", "160000": "a submodule", "040000": "a folder"}
REMOVED_MODE: Final = "100644"
CREATED: Final = 201
# How many hex characters of the work's SHA-256 name its branch.
WORK_DIGITS: Final = 20


def round_branch(work: WorkName, round: int) -> str:
    """The round's branch: `sds/<the work's fingerprint, cut short>/round-<round>`. `work` is the
    work's name outside the record, its id and its first entry's time, so a work that arrives again
    under a deleted work's id never writes on the old one's branch. It's free text, holding a `:`,
    so its fingerprint, not its text, is the branch's segment; the branch's form is unchanged."""
    return _named_by_the_work(work, "round", round)


def revert_branch(work: WorkName, round: int) -> str:
    """The branch a rollback of the round's merge is written on:
    `sds/<the work's fingerprint, cut short>/revert-<round>`, named as `round_branch` names a
    round's."""
    return _named_by_the_work(work, "revert", round)


def onboarding_branch(repository: Repository, commit: str) -> str:
    """The branch onboarding pushes at `commit` to see which checks run on SDS's branches, and
    deletes: `sds/<a fingerprint, cut short>/onboarding`. It's named by the repository and the
    commit, so a second run at the same commit finds the first one's branch."""
    named = fingerprint_of(f"{repository.path} {a_commit(commit)}").sha256[:WORK_DIGITS]
    return a_branch(f"sds/{named}/onboarding")


def _named_by_the_work(work: WorkName, what: str, round: int) -> str:
    check_text(work, "a work's name")
    a_count(round, "a round")
    return a_branch(f"sds/{fingerprint_of(work).sha256[:WORK_DIGITS]}/{what}-{round}")


def _a_path(path: str) -> str:
    check_text(path, "a change's path")
    check_path(path, "a change's path")
    if "\x00" in path:
        raise ValueError("a change's path holds a NUL")
    if any(segment.lower() == ".git" for segment in path.split("/")):
        raise ValueError("a change's path has a .git segment")
    return path


@dataclass(frozen=True)
class Written:
    """A file added or changed: its path from the repository's root, its whole content, its mode."""

    path: str
    content: bytes
    mode: str

    def __post_init__(self) -> None:
        _a_path(self.path)
        if type(self.content) is not bytes:
            raise ValueError("a change's content is bytes")
        if isinstance(self.mode, str) and self.mode in OTHER_MODES:
            named = OTHER_MODES[self.mode]
            raise ValueError(f"a change's mode is {named}'s; only a regular file is written")
        if type(self.mode) is not str or self.mode not in FILE_MODES:
            raise ValueError("a change's mode is 100644 or 100755")


@dataclass(frozen=True)
class Removed:
    """A file removed: its path from the repository's root."""

    path: str

    def __post_init__(self) -> None:
        _a_path(self.path)


type Change = Written | Removed


def permit_for_branch(
    repository: Repository, base: str, branch: str, *, head: str | None = None
) -> Permit:
    """Allows exactly the write's requests, for `repository`, the base `base`, and the branch
    `branch`, and the read of the commit `head`, when the branch's read returned it."""
    git = f"{repository.path}/git"
    allowed = {
        ("GET", f"{git}/commits/{a_commit(base)}"),
        ("POST", f"{git}/blobs"),
        ("POST", f"{git}/trees"),
        ("POST", f"{git}/commits"),
        ("POST", f"{git}/refs"),
        ("GET", f"{git}/ref/heads/{a_branch(branch)}"),
    }
    if head is not None:
        allowed.add(("GET", f"{git}/commits/{a_commit(head)}"))
    named = frozenset(allowed)

    def permit(method: str, host: str, path: str) -> bool:
        return host == API_HOST and (method, path) in named

    return permit


@dataclass(frozen=True)
class _Round:
    """One write's own values, once checked."""

    asked: str
    branch: str
    base: str
    permit: Permit


class _GitHubRefused(Exception):
    """GitHub refused a create before the reference request; nothing after it is sent."""

    def __init__(self, reply: Reply) -> None:
        super().__init__(f"GitHub answered {reply.status}")
        self.reply = reply


class GitHubBranchWriter:
    def __init__(
        self, repository: Repository, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(repository, Repository) or not isinstance(token, SecretValue):
            raise ValueError(
                "a branch writer takes one repository and its token as a secret's value"
            )
        self._repository = repository
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._git = f"{repository.path}/git"

    def __repr__(self) -> str:
        return f"GitHubBranchWriter({self._repository.owner}/{self._repository.name})"

    def write_round(
        self,
        work: WorkName,
        round: int,
        base: str,
        message: str,
        changes: list[Change] | tuple[Change, ...],
    ) -> BranchAnswer:
        """Write the round `round` of the work `work` as one commit on the round's new branch: the
        `changes`, on the commit `base`, with the commit's message `message`.

        Already there: the branch holds a commit of the same tree, with `base` its one parent.
        """
        branch = round_branch(work, round)
        a_commit(base)
        check_text(message, "the commit's message")
        self._check_changes(message, changes)
        asked = f"write round {round} on {branch}, from {base}"
        this = _Round(asked, branch, base, permit_for_branch(self._repository, base, branch))
        try:
            tree, commit = self._build(this, message, changes)
            return self._reference(this, tree, commit)
        except _GitHubRefused as refused:
            said, githubs = _said(refused.reply)
            return self._refused(asked, Why.GITHUB, said, githubs)
        except CouldntCheck as gap:
            # Not swallowed: a write whose outcome can't be told gives couldn't check, the
            # fourth answer, with the reason.
            reason = self._scrubbed(str(gap))
            return BranchAnswer(asked, BranchWrite.COULDNT_CHECK, reason=reason)

    def _check_changes(self, message: str, changes: list[Change] | tuple[Change, ...]) -> None:
        if type(changes) not in {list, tuple} or not changes:
            raise ValueError("a round's changes are a list of one change or more")
        if any(type(change) not in {Written, Removed} for change in changes):
            raise ValueError("a round's change is a file written or a file removed")
        paths = [change.path for change in changes]
        if len(set(paths)) != len(paths):
            raise ValueError("a round's changes give a path twice")
        sent = [message, *paths]
        contents = [change.content for change in changes if isinstance(change, Written)]
        if any(self._holds_the_token(text.encode()) for text in sent) or any(
            self._holds_the_token(content) for content in contents
        ):
            raise ValueError("the commit's message or a change holds the token")

    def _build(
        self, this: _Round, message: str, changes: list[Change] | tuple[Change, ...]
    ) -> tuple[str, str]:
        """The tree and the commit made for the round, before its branch's reference."""
        base_tree = replies.commit(
            replies.field(self._commit(this.base, this.permit), "tree"), "sha"
        )
        entries = [self._entry(change, this.permit) for change in changes]
        made = self._create("trees", {"base_tree": base_tree, "tree": entries}, this.permit)
        tree = replies.commit(made, "sha")
        body = {"message": message, "tree": tree, "parents": [this.base]}
        commit = self._create("commits", body, this.permit)
        if replies.tree_and_parents(commit) != (tree, (this.base,)):
            raise CouldntCheck("GitHub's commit names another tree or parent than it was given")
        return tree, replies.commit(commit, "sha")

    def _entry(self, change: Change, permit: Permit) -> dict[str, object]:
        if isinstance(change, Removed):
            return {"path": change.path, "mode": REMOVED_MODE, "type": "blob", "sha": None}
        content = base64.b64encode(change.content).decode()
        blob = replies.commit(
            self._create("blobs", {"content": content, "encoding": "base64"}, permit), "sha"
        )
        if blob != blob_id(change.content):
            raise CouldntCheck("GitHub's blob names other content than it was given")
        return {"path": change.path, "mode": change.mode, "type": "blob", "sha": blob}

    def _reference(self, this: _Round, tree: str, commit: str) -> BranchAnswer:
        body = json.dumps({"ref": f"refs/heads/{this.branch}", "sha": commit}).encode()
        try:
            reply = self._send("POST", f"{self._git}/refs", this.permit, body)
        except NoAnswer as failure:
            # Not swallowed: the outcome is unknown, and `_settle` reads the branch.
            return self._settle(this, tree, str(failure))
        if reply.status in REFUSALS:
            return self._after_refusal(this, tree, reply)
        if reply.status != CREATED:
            return self._settle(this, tree, f"GitHub answered {reply.status}")
        try:
            landed = GitHubWriter._ref_commit(replies.created(reply), this.branch)
        except CouldntCheck as wrong:
            # Not swallowed: a reply of the wrong shape leaves the outcome unknown, so `_settle`
            # reads the branch.
            return self._settle(this, tree, str(wrong))
        if landed != commit:
            return self._settle(this, tree, "GitHub's reply to the reference names another commit")
        return BranchAnswer(this.asked, BranchWrite.DONE, commit)

    def _settle(self, this: _Round, tree: str, gap: str) -> BranchAnswer:
        """An unknown outcome, settled by reading the branch. Nothing is sent again."""
        try:
            head, rounds = self._branch_holds(this, tree)
        except CouldntCheck as unread:
            raise CouldntCheck(
                f"{gap}, and the branch couldn't be read after it: {unread}. The reference "
                "request wasn't sent again"
            ) from None
        if head is None:
            raise CouldntCheck(
                f"{gap}, and the branch isn't there, though it may still be made. The reference "
                "request wasn't sent again"
            )
        if rounds:
            return BranchAnswer(this.asked, BranchWrite.ALREADY_THERE, head)
        return self._taken(this, gap, head)

    def _after_refusal(self, this: _Round, tree: str, reply: Reply) -> BranchAnswer:
        """GitHub refused the reference. Which case is told by reading the branch, never by
        GitHub's text: a branch that isn't there leaves the refusal GitHub's own."""
        said, githubs = _said(reply)
        try:
            head, rounds = self._branch_holds(this, tree)
        except CouldntCheck as unread:
            # Not swallowed: GitHub's refusal stands; the reason says the case couldn't be told.
            untold = f"{said}; what the branch holds couldn't be checked: {unread}"
            return self._refused(this.asked, Why.GITHUB, untold, githubs)
        if head is None:
            return self._refused(this.asked, Why.GITHUB, said, githubs)
        if rounds:
            return BranchAnswer(this.asked, BranchWrite.ALREADY_THERE, head)
        return self._taken(this, said, head)

    def _branch_holds(self, this: _Round, tree: str) -> tuple[str | None, bool]:
        """The branch's head, or None when it isn't there, and whether that head is the round's:
        a commit of `tree`, with the base as its one parent."""
        reply = self._get(f"{self._git}/ref/heads/{this.branch}", this.permit)
        if reply.status == replies.NOT_FOUND:
            return None, False
        head = GitHubWriter._ref_commit(replies.object_from(reply), this.branch)
        permit = permit_for_branch(self._repository, this.base, this.branch, head=head)
        return head, replies.tree_and_parents(self._commit(head, permit)) == (tree, (this.base,))

    def _taken(self, this: _Round, said: str, head: str) -> BranchAnswer:
        taken = f"{said}; the branch {this.branch} holds {head}, which isn't the round's"
        return self._refused(this.asked, Why.TAKEN, taken)

    def _refused(
        self, asked: str, why: Why, reason: str, message: str | None = None
    ) -> BranchAnswer:
        """A refusal. GitHub's `message`, if any, is given as GitHub's reason only when the token
        scrubbed from it changes nothing."""
        githubs_reason = (
            message if message is not None and self._scrubbed(message) == message else None
        )
        return BranchAnswer(
            asked,
            BranchWrite.REFUSED,
            why=why,
            reason=self._scrubbed(reason),
            githubs_reason=githubs_reason,
        )

    def _commit(self, sha: str, permit: Permit) -> dict[str, object]:
        """GitHub's commit `sha`, from the Git database, once its reply names that commit."""
        return replies.the_commit(self._get(f"{self._git}/commits/{sha}", permit), sha)

    def _create(self, kind: str, body: dict[str, object], permit: Permit) -> dict[str, object]:
        """GitHub's reply to a create of a blob, a tree, or a commit, sent once."""
        try:
            reply = self._send("POST", f"{self._git}/{kind}", permit, json.dumps(body).encode())
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None
        if reply.status in REFUSALS:
            raise _GitHubRefused(reply)
        if reply.status != CREATED:
            raise CouldntCheck(f"GitHub answered {reply.status}")
        return replies.created(reply)

    def _get(self, path: str, permit: Permit) -> Reply:
        try:
            return self._send("GET", path, permit, None)
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None

    def _send(self, method: str, path: str, permit: Permit, body: bytes | None) -> Reply:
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

    def _holds_the_token(self, data: bytes) -> bool:
        return self._token.reveal().encode(errors="surrogatepass") in data

    def _scrubbed(self, text: str) -> str:
        return scrub(text, [self._token])


def blob_id(content: bytes) -> str:
    """Git's SHA-1 for a blob of `content`: what GitHub's reply must name for it."""
    header = f"blob {len(content)}\0".encode()
    return hashlib.sha1(header + content, usedforsecurity=False).hexdigest()


def _said(reply: Reply) -> tuple[str, str | None]:
    """What GitHub answered, for a reason, and GitHub's own message, if it's short plain text."""
    message = replies.githubs_reason(reply)
    return f"GitHub answered {reply.status}" + (f": {message}" if message else ""), message
