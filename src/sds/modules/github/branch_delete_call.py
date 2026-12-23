"""The delete of a round's branch, or a rollback's, as a call: what the work's stage asks the GitHub
module, and what the module replies.

The ask holds the `branch` to delete and SDS's `commit`, the head it must still have, so it names
what will be deleted before anything is sent (rule 25). Which repository is the station's. The
reply holds that `branch` and `commit`, the delete's `answer` by its value, and, only when the
branch is left, the `head` it holds. It never holds the delete's reason, so none of GitHub's words
reaches the record through it (rule 23). The same answer gives the same text.

`read_reply` is strict (rule 30): text of any other shape, and a reply about another branch or
commit, raise `CouldntCheck`, with a reason in fixed words that never repeats the reply. A reply of
couldn't check gives couldn't check, with `COULDNT_DELETE`.
"""

from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import commit_in, json_object
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import an_sds_branch, an_sds_commit, asked_to_delete
from sds.modules.github.repository import a_commit

WHAT: Final = "the branch delete"
COULDNT_DELETE: Final = "the GitHub module couldn't check the branch delete"

ASK_KEYS: Final = frozenset({"branch", "commit"})
REPLY_KEYS: Final = ASK_KEYS | {"answer"}
WITH_HEAD: Final = REPLY_KEYS | {"head"}


def ask(branch: str, commit: str) -> str:
    """The ask to delete SDS's branch `branch` while its head is `commit`. Anything but a
    round's branch or a rollback's, and a commit, is refused with `ValueError`."""
    return compact_text({"branch": an_sds_branch(branch), "commit": an_sds_commit(commit)})


def asked(text: str) -> tuple[str, str]:
    """The branch and commit an ask names, for the module that's asked. Anything but the shape
    `ask` writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the branch delete's")
        return an_sds_branch(body["branch"]), an_sds_commit(commit_in(body, "commit", WHAT))
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(branch: str, commit: str, deleted: DeleteAnswer) -> str:
    """The reply's text for the delete of `branch` at `commit`. Anything but a delete's answer is
    refused with `ValueError`."""
    if type(deleted) is not DeleteAnswer:
        raise ValueError("a branch delete's reply holds a delete's answer")
    written: dict[str, object] = {
        "branch": an_sds_branch(branch),
        "commit": an_sds_commit(commit),
        "answer": deleted.answer.value,
    }
    if deleted.head is not None:
        written["head"] = a_commit(deleted.head)
    return compact_text(written)


def read_reply(text: object, branch: str, commit: str) -> DeleteAnswer:
    """The delete in a reply's text, which is expected to be about `branch` at `commit`."""
    asked_for = asked_to_delete(branch, commit)
    body = json_object(text, WHAT)
    said = body.get("answer")
    answer = next((each for each in BranchDelete if each.value == said), None)
    if type(said) is not str or answer is None:
        raise CouldntCheck("the reply's answer isn't a branch delete's answer")
    if set(body) != (WITH_HEAD if answer is BranchDelete.LEFT else REPLY_KEYS):
        raise CouldntCheck("the reply's keys aren't the branch delete's for its answer")
    if body["branch"] != branch or commit_in(body, "commit", WHAT) != commit:
        raise CouldntCheck("the reply is about a branch or a commit that isn't the one asked")
    if answer is BranchDelete.COULDNT_CHECK:
        return DeleteAnswer(asked_for, answer, reason=COULDNT_DELETE)
    if answer is BranchDelete.LEFT:
        return DeleteAnswer(asked_for, answer, head=commit_in(body, "head", WHAT))
    return DeleteAnswer(asked_for, answer)
