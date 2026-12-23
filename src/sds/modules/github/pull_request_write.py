"""The write through a pull request, for a default branch that requires one (the model, "How Release
merges"; rules 21, 25, and 27).

The GitHub module, never a model, finds the pull request it opened from the round's branch into the
default branch, or opens one, and merges it with a merge commit (`merge_method` "merge"), passing
the candidate as the head GitHub must find, so a branch that moved since isn't merged. The default
branch's rule refuses a pull request that's behind it, so GitHub merges only while the default
branch is at the commit Verify saw.

Asking again is safe (rule 21). A pull request from the round's branch that already merged with
the candidate as its head gives merged again, with its merge commit; an open one is merged, not
opened again. Before anything is
opened or merged, the default branch is read: holding the candidate is already there, and any other
commit than the one Verify saw is refused as moved, as for a branch that takes the candidate
directly.

GitHub's refusal of the merge is told by reading, never by GitHub's text: the default branch off the
commit Verify saw, or the pull request's head off the candidate, is refused as moved, and the work
goes round again (D-98); a pull request that merged after all is merged; anything else is GitHub's
own refusal (D-127), with GitHub's message as its reason when it's short and plain. A merge whose
outcome isn't known is settled by reading the pull request; merged is merged, and anything else is
couldn't check, since it may still merge. Nothing is sent again.

Merged gives the merge commit, its tree, and the candidate's tree: Release matches the files
(rule 27). Its permits name the open, and the merge of the one pull request found or opened, on
this repository (rule 25). The token goes only into the Authorization header, and is scrubbed from
every reason (rule 23).
"""

import json
from collections.abc import Callable
from typing import Final

from sds.identity_and_secrets.outbound import NoAnswer, Permit, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.branch_rule import Listed
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository import API_HOST, Repository, a_branch, a_count
from sds.modules.github.write_answers import Put, PutAnswer, Why, refused

CREATED: Final = 201
# A 4xx reply to the merge: GitHub didn't take it.
REFUSALS: Final = range(400, 500)
BODY: Final = "Opened by SDS to merge its commit, once the branch's required checks passed on it."


def permit_to_open(repository: Repository) -> Permit:
    """Allows exactly the open of a pull request on `repository`."""

    def permit(method: str, host: str, path: str) -> bool:
        return host == API_HOST and (method, path) == ("POST", f"{repository.path}/pulls")

    return permit


def permit_to_merge(repository: Repository, number: int) -> Permit:
    """Allows exactly the merge of pull request `number` on `repository`."""
    a_count(number, "a pull request's number")
    merge = ("PUT", f"{repository.path}/pulls/{number}/merge")

    def permit(method: str, host: str, path: str) -> bool:
        return host == API_HOST and (method, path) == merge

    return permit


type Send = Callable[[str, str, Permit, bytes], Reply]


class PullRequestWrite:
    """`send` sends one write, by method, path, permit, and body, as the writer sends its own."""

    def __init__(
        self, repository: Repository, token: SecretValue, reader: GitHubReader, send: Send
    ) -> None:
        self._repository = repository
        self._token = token
        self._reader = reader
        self._send = send

    def merge(
        self,
        asked: str,
        branch: str,
        head: str,
        candidate: str,
        verified: str,
        read_tip: Callable[[], str],
    ) -> PutAnswer:
        """Merge the pull request from `head` into the default branch `branch`, while the branch is
        at `verified`, expecting `candidate` as its head. `read_tip` reads the default branch's
        commit. Raises `CouldntCheck` when the outcome can't be told."""
        a_branch(head)
        found = self._found(head, branch)
        merged = next(
            (each.merge_commit for each in found if each.head == candidate and each.merge_commit),
            None,
        )
        if merged is not None:
            return self._merged(asked, merged, candidate)
        tip = read_tip()
        if tip == candidate or self._is_ancestor(candidate, tip):
            return PutAnswer(asked, Put.ALREADY_THERE, tip)
        if tip != verified:
            moved = f"the default branch {branch} is at {tip}, not {verified}"
            return refused(asked, Why.BRANCH_MOVED, moved, self._token)
        if not self._is_ancestor(verified, candidate):
            apart = f"{verified} isn't an ancestor of {candidate}"
            return refused(asked, Why.CANDIDATE, apart, self._token)
        opened = next((each.number for each in found if each.open), None)
        number = self._open(head, branch) if opened is None else opened
        return self._merge(asked, number, candidate, verified, read_tip)

    def _found(self, head: str, branch: str) -> tuple[Listed, ...]:
        return _value(self._reader.pull_requests(head, branch))

    def _open(self, head: str, branch: str) -> int:
        """The number of the pull request opened from `head` into `branch`. Any other outcome is
        couldn't check: the next try finds one that opened."""
        body = json.dumps(
            {"title": f"SDS: {head}", "head": head, "base": branch, "body": BODY}
        ).encode()
        path = f"{self._repository.path}/pulls"
        try:
            reply = self._send("POST", path, permit_to_open(self._repository), body)
        except NoAnswer as failure:
            # Not swallowed: the open's outcome is unknown; the next try lists what opened.
            raise CouldntCheck(f"the pull request's open had no answer: {failure}") from None
        if reply.status != CREATED:
            raise CouldntCheck(f"GitHub answered {reply.status} to the pull request's open")
        opened = replies.created(reply)
        if replies.text(replies.field(opened, "head"), "ref") != head:
            raise CouldntCheck("GitHub opened a pull request from another branch")
        return replies.whole_number(opened, "number")

    def _merge(
        self, asked: str, number: int, candidate: str, verified: str, read_tip: Callable[[], str]
    ) -> PutAnswer:
        body = json.dumps({"merge_method": "merge", "sha": candidate}).encode()
        path = f"{self._repository.path}/pulls/{number}/merge"
        try:
            reply = self._send("PUT", path, permit_to_merge(self._repository, number), body)
        except NoAnswer as failure:
            # Not swallowed: the outcome is unknown, and the read in `_settle` settles it.
            return self._settle(asked, number, candidate, str(failure))
        if reply.status in REFUSALS:
            return self._refusal(asked, number, candidate, verified, reply, read_tip)
        if reply.status != 200:
            return self._settle(asked, number, candidate, f"GitHub answered {reply.status}")
        try:
            said = replies.object_from(reply)
            if not replies.flag(said, "merged"):
                raise CouldntCheck("GitHub's reply to the merge says it didn't merge")
            commit = replies.commit(said, "sha")
        except CouldntCheck as wrong:
            # Not swallowed: a reply of the wrong shape leaves the outcome unknown, so `_settle`
            # reads the pull request.
            return self._settle(asked, number, candidate, str(wrong))
        return self._merged(asked, commit, candidate)

    def _settle(self, asked: str, number: int, candidate: str, gap: str) -> PutAnswer:
        """An unknown outcome, settled by reading the pull request: merged only if it merged."""
        read = self._reader.pull_request(number)
        if read.answer is Read.THE_ANSWER and read.value is not None and read.value.merge_commit:
            return self._merged(asked, read.value.merge_commit, candidate)
        raise CouldntCheck(
            f"{gap}; pull request {number} isn't read as merged, and may still merge. It wasn't "
            "sent again"
        )

    def _refusal(
        self,
        asked: str,
        number: int,
        candidate: str,
        verified: str,
        reply: Reply,
        read_tip: Callable[[], str],
    ) -> PutAnswer:
        """GitHub refused the merge. Which case is told by reading the default branch and the
        pull request, never by GitHub's text."""
        message = replies.githubs_reason(reply)
        said = f"GitHub answered {reply.status}" + (f": {message}" if message is not None else "")
        try:
            tip = read_tip()
            pull = _value(self._reader.pull_request(number))
        except CouldntCheck as unread:
            # Not swallowed: GitHub's refusal stands; the reason says the case couldn't be told.
            untold = f"{said}; the default branch or the pull request couldn't be read: {unread}"
            return refused(asked, Why.GITHUB, untold, self._token, message)
        if pull.merge_commit is not None:
            return self._merged(asked, pull.merge_commit, candidate)
        if tip != verified or pull.head_commit != candidate:
            moved = f"{said}; the default branch is at {tip}, and the pull request's head at "
            moved += f"{pull.head_commit}"
            return refused(asked, Why.BRANCH_MOVED, moved, self._token)
        return refused(asked, Why.GITHUB, said, self._token, message)

    def _merged(self, asked: str, commit: str, candidate: str) -> PutAnswer:
        """Merged, with the merge commit's tree and the candidate's, for Release to match."""
        tree = _value(self._reader.tree(commit))
        candidate_tree = _value(self._reader.tree(candidate))
        return PutAnswer(asked, Put.MERGED, commit, tree=tree, candidate_tree=candidate_tree)

    def _is_ancestor(self, ancestor: str, descendant: str) -> bool:
        return _value(self._reader.is_ancestor(ancestor, descendant))


def _value[T](read: GitHubAnswer[T]) -> T:
    """A read's value, or `CouldntCheck` with its reason."""
    if read.answer is not Read.THE_ANSWER or read.value is None:
        raise CouldntCheck(read.reason or f"GitHub's read gave {read.answer.value}")
    return read.value
