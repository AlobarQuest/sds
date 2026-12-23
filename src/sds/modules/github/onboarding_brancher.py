"""The GitHub module's one write at onboarding: a branch at a commit that's already in the
repository, with no new commit, so the checks that run on the branches SDS pushes can be seen.

The branch is `branch_writer.onboarding_branch`'s, and `branch_deleter` deletes it. The reference
request is sent once, never again (rule 21). When GitHub refuses it, or its outcome isn't known, the
branch is read: at the commit, it's already there; at any other, it's taken, and left.

Its permit names each exact request, body and all, for its one repository (rule 25). The token goes
only into the Authorization header, and is scrubbed from every reason (rule 23). What GitHub returns
is checked before it's used (rule 30).
"""

import json

from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, Reply, seconds
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_answers import BranchAnswer, BranchWrite, Why
from sds.modules.github.branch_writer import CREATED, onboarding_branch
from sds.modules.github.default_branch import ref_commit
from sds.modules.github.repository import API_HOST, ExactPermit, Repository, a_commit
from sds.modules.github.writer import REFUSALS, WRITE_HEADERS, WRITER_HEADERS


def reference_to(branch: str, commit: str) -> bytes:
    return json.dumps({"ref": f"refs/heads/{branch}", "sha": commit}).encode()


def permit_for_onboarding(repository: Repository, commit: str) -> ExactPermit:
    """Allows the one reference request for `repository`'s onboarding branch at `commit`, and that
    branch's read."""
    branch = onboarding_branch(repository, commit)
    git = f"{repository.path}/git"
    return ExactPermit(
        frozenset(
            {
                ("POST", f"{git}/refs", reference_to(branch, commit)),
                ("GET", f"{git}/ref/heads/{branch}", None),
            }
        )
    )


class GitHubOnboardingBrancher:
    def __init__(
        self, repository: Repository, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(repository, Repository) or not isinstance(token, SecretValue):
            raise ValueError("a brancher takes one repository and its token as a secret's value")
        self._repository = repository
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def __repr__(self) -> str:
        return f"GitHubOnboardingBrancher({self._repository.owner}/{self._repository.name})"

    def push(self, commit: str) -> BranchAnswer:
        """Make the onboarding branch at `commit`. Already there: it holds `commit`."""
        branch = onboarding_branch(self._repository, a_commit(commit))
        asked = asked_to_push(branch, commit)
        permit = permit_for_onboarding(self._repository, commit)
        path = f"{self._repository.path}/git/refs"
        refused = False
        try:
            reply = self._send("POST", path, permit, reference_to(branch, commit))
            refused = reply.status in REFUSALS
            said = f"GitHub answered {reply.status}"
            if reply.status == CREATED and self._names(reply, branch, commit):
                return BranchAnswer(asked, BranchWrite.DONE, commit)
        except NoAnswer as failure:
            # Not swallowed: the outcome isn't known, so the branch is read below.
            said = str(failure)
        try:
            head = self._head(branch, permit)
        except CouldntCheck as unread:
            # Not swallowed: couldn't check, with both reasons.
            return self._couldnt(asked, f"{said}, and the branch couldn't be read: {unread}")
        if head == commit:
            return BranchAnswer(asked, BranchWrite.ALREADY_THERE, commit)
        if head is not None:
            taken = f"{said}; the branch holds another commit"
            return self._refused(asked, Why.TAKEN, taken)
        if refused:
            return self._refused(asked, Why.GITHUB, said)
        return self._couldnt(asked, f"{said}, and the branch isn't there yet")

    @staticmethod
    def _names(reply: Reply, branch: str, commit: str) -> bool:
        """Whether GitHub's reply to the reference names the branch at `commit`."""
        try:
            return ref_commit(replies.created(reply), branch) == commit
        except CouldntCheck:
            # Not swallowed: a reply of another shape leaves the outcome unknown, so the caller
            # reads the branch.
            return False

    def _head(self, branch: str, permit: ExactPermit) -> str | None:
        """The branch's head, or None when it isn't there."""
        path = f"{self._repository.path}/git/ref/heads/{branch}"
        try:
            reply = self._send("GET", path, permit, None)
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None
        if reply.status == replies.NOT_FOUND:
            return None
        return ref_commit(replies.object_from(reply), branch)

    def _send(self, method: str, path: str, permit: ExactPermit, body: bytes | None) -> Reply:
        if not permit.allows(method, path, body):
            raise Refused("the branch's permit doesn't name this request")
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

    def _refused(self, asked: str, why: Why, reason: str) -> BranchAnswer:
        return BranchAnswer(asked, BranchWrite.REFUSED, why=why, reason=self._scrubbed(reason))

    def _couldnt(self, asked: str, reason: str) -> BranchAnswer:
        return BranchAnswer(asked, BranchWrite.COULDNT_CHECK, reason=self._scrubbed(reason))

    def _scrubbed(self, reason: str) -> str:
        return scrub(reason, [self._token])


def asked_to_push(branch: str, commit: str) -> str:
    """What the push says it will make, before it does."""
    return f"push the branch {branch} at {commit}"
