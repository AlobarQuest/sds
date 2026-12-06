"""The GitHub writer: one write, a candidate commit put onto one repository's default branch.

The write is GitHub's "Update a reference" (`PATCH /repos/{owner}/{repo}/git/refs/heads/{branch}`)
with `sha` the candidate and `force` false, so GitHub takes it only as a fast-forward. What lands
is the candidate commit itself, the one Verify checked, matched by its SHA (rule 27); no merge or
squash commit is made.

Before the write, it reads the default branch's name and its commit, and refuses, sending nothing
that changes the branch, unless the branch is at the commit Verify saw and the candidate is built
on it. GitHub's fast-forward check guards the moment between that read and the write: a branch
that moved off the candidate's line in it is refused. The write is sent once, never again. A
refusal, or an outcome that isn't known, is settled by reading the branch again (rule 21).

Its permit names the three exact requests, for its one repository's default branch (rule 25).
The token goes only into the Authorization header, and is scrubbed from every reason (rule 23).
"""

import json
from typing import Final

from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Permit, Reply, seconds
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.reader import HEADERS, GitHubReader
from sds.modules.github.repository import API_HOST, Repository, a_branch, a_commit
from sds.modules.github.write_answers import GITHUBS_REASON, Put, PutAnswer, Why

WRITER_HEADERS: Final = {**HEADERS, "User-Agent": "sds-github-writer/1"}
WRITE_HEADERS: Final = {**WRITER_HEADERS, "Content-Type": "application/json"}
# A 4xx reply to the write: GitHub didn't take it.
REFUSALS: Final = range(400, 500)


def permit_for_write(repository: Repository, branch: str) -> Permit:
    """Allows exactly the write's three requests, for `repository`'s branch `branch`."""
    a_branch(branch)
    allowed = frozenset(
        {
            ("GET", repository.path),
            ("GET", f"{repository.path}/git/ref/heads/{branch}"),
            ("PATCH", f"{repository.path}/git/refs/heads/{branch}"),
        }
    )

    def permit(method: str, host: str, path: str) -> bool:
        return host == API_HOST and (method, path) in allowed

    return permit


class GitHubWriter:
    def __init__(
        self, repository: Repository, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(repository, Repository) or not isinstance(token, SecretValue):
            raise ValueError("a writer takes one repository and its token as a secret's value")
        self._repository = repository
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._reader = GitHubReader(repository, token, outbound, timeout=timeout)

    def __repr__(self) -> str:
        return f"GitHubWriter({self._repository.owner}/{self._repository.name})"

    def put_on_default_branch(self, candidate: str, verified: str) -> PutAnswer:
        """Put `candidate`, the commit Verify checked, onto the default branch, if the branch is
        still at `verified`, the commit Verify saw there, and `candidate` is built on it.

        Already there: the branch holds the candidate, as its commit or an ancestor of it.
        """
        a_commit(candidate)
        a_commit(verified)
        asked = f"put {candidate} on the default branch at {verified}"
        try:
            return self._put(asked, candidate, verified)
        except CouldntCheck as gap:
            # Not swallowed: a write whose outcome can't be told gives couldn't check, the
            # fourth answer, with the reason.
            return PutAnswer(asked, Put.COULDNT_CHECK, reason=self._scrubbed(str(gap)))

    def _put(self, asked: str, candidate: str, verified: str) -> PutAnswer:
        branch = self._default_branch()
        permit = permit_for_write(self._repository, branch)
        tip = self._tip(branch, permit)
        if self._holds(tip, candidate):
            return PutAnswer(asked, Put.ALREADY_THERE, tip)
        if tip != verified:
            moved = f"the default branch {branch} is at {tip}, not {verified}"
            return self._refused(asked, Why.BRANCH_MOVED, moved)
        if not self._is_ancestor(verified, candidate):
            apart = f"{verified} isn't an ancestor of {candidate}"
            return self._refused(asked, Why.CANDIDATE, apart)
        return self._write(asked, branch, permit, candidate, verified)

    def _write(
        self, asked: str, branch: str, permit: Permit, candidate: str, verified: str
    ) -> PutAnswer:
        body = json.dumps({"sha": candidate, "force": False}).encode()
        path = f"{self._repository.path}/git/refs/heads/{branch}"
        try:
            reply = self._send("PATCH", path, permit, body)
        except NoAnswer as failure:
            # Not swallowed: the outcome is unknown, and the read in `_settle` settles it.
            return self._settle(asked, branch, permit, candidate, str(failure))
        if reply.status in REFUSALS:
            return self._refusal(asked, branch, permit, candidate, verified, reply)
        if reply.status != 200:
            return self._settle(asked, branch, permit, candidate, f"GitHub answered {reply.status}")
        try:
            landed = self._ref_commit(replies.object_from(reply), branch)
        except CouldntCheck as wrong:
            # Not swallowed: a reply of the wrong shape leaves the outcome unknown, so `_settle`
            # reads the branch.
            return self._settle(asked, branch, permit, candidate, str(wrong))
        if landed != candidate:
            gap = f"GitHub's reply to the write names {landed}"
            return self._settle(asked, branch, permit, candidate, gap)
        return PutAnswer(asked, Put.DONE, candidate)

    def _settle(
        self, asked: str, branch: str, permit: Permit, candidate: str, gap: str
    ) -> PutAnswer:
        """An unknown outcome, settled by reading the branch. Done only if it holds the candidate;
        otherwise couldn't check, since the write may still land. Nothing is sent again."""
        try:
            tip = self._tip(branch, permit)
            held = self._holds(tip, candidate)
        except CouldntCheck as unread:
            unknown = f"{gap}, and what the branch holds couldn't be checked after it: {unread}"
            raise CouldntCheck(unknown) from None
        if held:
            return PutAnswer(asked, Put.DONE, tip)
        raise CouldntCheck(
            f"{gap}; the default branch {branch} is at {tip}, which doesn't hold {candidate}, "
            "and the write may still land. It wasn't sent again"
        )

    def _refusal(
        self, asked: str, branch: str, permit: Permit, candidate: str, verified: str, reply: Reply
    ) -> PutAnswer:
        """GitHub refused the write. Which case is told by reading the branch, never by GitHub's
        text, which is repeated only in its reason and, for GitHub's own case, as GitHub's reason."""
        message = _githubs_reason(reply)
        said = f"GitHub answered {reply.status}" + (f": {message}" if message is not None else "")
        try:
            tip = self._tip(branch, permit)
            held = tip != verified and self._holds(tip, candidate)
        except CouldntCheck as unread:
            # Not swallowed: GitHub's refusal stands; the reason says the case couldn't be told.
            untold = f"{said}; what the branch holds couldn't be checked: {unread}"
            return self._refused(asked, Why.GITHUB, untold, message)
        if held:
            return PutAnswer(asked, Put.ALREADY_THERE, tip)
        if tip != verified:
            moved = f"{said}; the default branch {branch} is at {tip}, not {verified}"
            return self._refused(asked, Why.BRANCH_MOVED, moved)
        return self._refused(asked, Why.GITHUB, said, message)

    def _refused(self, asked: str, why: Why, reason: str, message: str | None = None) -> PutAnswer:
        """A refusal. GitHub's `message`, if any, is given as GitHub's reason only when the token
        scrubbed from it changes nothing."""
        githubs_reason = (
            message if message is not None and self._scrubbed(message) == message else None
        )
        return PutAnswer(
            asked,
            Put.REFUSED,
            why=why,
            reason=self._scrubbed(reason),
            githubs_reason=githubs_reason,
        )

    def _default_branch(self) -> str:
        own = self._repository.path
        body = self._read(own, _permit_for_the_repository(self._repository))
        branch = replies.text(body, "default_branch")
        if self._scrubbed(branch) != branch:
            raise CouldntCheck("GitHub's default_branch holds the token")
        try:
            return a_branch(branch)
        except ValueError:
            # Not swallowed: a name of the wrong shape is couldn't check, with this reason.
            raise CouldntCheck("GitHub's default_branch isn't a branch's name") from None

    def _tip(self, branch: str, permit: Permit) -> str:
        body = self._read(f"{self._repository.path}/git/ref/heads/{branch}", permit)
        return self._ref_commit(body, branch)

    @staticmethod
    def _ref_commit(body: dict[str, object], branch: str) -> str:
        """The commit a ref of the branch `branch` names, from GitHub's reply about it."""
        if replies.text(body, "ref") != f"refs/heads/{branch}":
            raise CouldntCheck("GitHub's ref names another ref")
        target = replies.field(body, "object")
        replies.one_of(target, "type", frozenset({"commit"}))
        return replies.commit(target, "sha")

    def _holds(self, tip: str, candidate: str) -> bool:
        return tip == candidate or self._is_ancestor(candidate, tip)

    def _is_ancestor(self, ancestor: str, descendant: str) -> bool:
        found = self._reader.is_ancestor(ancestor, descendant)
        if found.answer is not Read.THE_ANSWER:
            raise CouldntCheck(found.reason or f"GitHub's comparison gave {found.answer.value}")
        return found.value is True

    def _read(self, path: str, permit: Permit) -> dict[str, object]:
        try:
            reply = self._send("GET", path, permit, None)
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None
        return replies.object_from(reply)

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

    def _scrubbed(self, text: str) -> str:
        return scrub(text, [self._token])


def _permit_for_the_repository(repository: Repository) -> Permit:
    """Allows exactly the read of `repository` itself, which names its default branch."""

    def permit(method: str, host: str, path: str) -> bool:
        return host == API_HOST and (method, path) == ("GET", repository.path)

    return permit


def _githubs_reason(reply: Reply) -> str | None:
    """GitHub's `message`, if it's short plain text; else None."""
    try:
        body = json.loads(reply.body)
    except (ValueError, RecursionError):
        # Not swallowed: GitHub's reason is extra detail; the status is given without it.
        return None
    message = body.get("message") if isinstance(body, dict) else None
    if isinstance(message, str) and GITHUBS_REASON.fullmatch(message):
        return message
    return None
