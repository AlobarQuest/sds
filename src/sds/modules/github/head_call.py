"""The head read as a call: what Release asks the GitHub module, and what the module replies.

Release asks for the commit the member's default branch points at, in a module call to
`files_changed_call.MODULE`. A call's ask and a reply's data are text, so each is a JSON object.
The ask holds the `commit` Release asks about, and nothing else: which repository is the station's.
The module ignores it except to echo it. The reply holds that `commit`, the read's `answer` by its
value, and, only when that answer is the answer, the `head`. It never holds a branch's name or the
read's reason, so none of GitHub's words reaches the record through it (rule 23). The same answer
gives the same text.

`read_reply` gives the head; it doesn't compare it with the commit. It's strict (rule 30): text of
any other shape, an answer of not there, which the head read never gives, and a commit other than
the one Release expects raise `CouldntCheck`, with a reason in fixed words that never repeats the
reply. A reply of couldn't check gives couldn't check, with `COULDNT_READ`.
"""

from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import commit_in, json_object
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.default_branch import HEAD_ASKED
from sds.modules.github.repository import a_commit

WHAT: Final = "the head read"
ASKED: Final = HEAD_ASKED
COULDNT_READ: Final = "the GitHub module couldn't check the head read"

ASK_KEYS: Final = frozenset({"commit"})
REPLY_KEYS: Final = ASK_KEYS | {"answer"}
WITH_HEAD: Final = REPLY_KEYS | {"head"}


def ask(commit: str) -> str:
    """The ask for the default branch's head, about `commit`. Anything but a commit is refused with
    `ValueError`."""
    return compact_text({"commit": a_commit(commit)})


def asked(text: str) -> str:
    """The commit an ask names, for the module that's asked. Anything but the shape `ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the head read's")
        return commit_in(body, "commit", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(commit: str, read: GitHubAnswer[str]) -> str:
    """The reply's text for the head read about `commit`. Anything but a head read's answer, and
    an answer of not there, are refused with `ValueError`."""
    if type(read) is not GitHubAnswer:
        raise ValueError("a head read's reply holds a read's answer")
    if read.answer is Read.NOT_THERE:
        raise ValueError("the head read never gives not there")
    written: dict[str, object] = {"commit": a_commit(commit), "answer": read.answer.value}
    if read.answer is Read.THE_ANSWER:
        written["head"] = a_commit(read.value)
    return compact_text(written)


def read_reply(text: object, commit: str) -> GitHubAnswer[str]:
    """The head read in a reply's text, which is expected to be about `commit`."""
    a_commit(commit)
    body = json_object(text, WHAT)
    said = body.get("answer")
    read = next((each for each in Read if each.value == said), None)
    if type(said) is not str or read is None:
        raise CouldntCheck("the reply's answer isn't a read's answer")
    if read is Read.NOT_THERE:
        raise CouldntCheck("the reply says not there, which the head read never gives")
    if set(body) != (WITH_HEAD if read is Read.THE_ANSWER else REPLY_KEYS):
        raise CouldntCheck("the reply's keys aren't the head read's for its answer")
    if commit_in(body, "commit", WHAT) != commit:
        raise CouldntCheck("the reply is about a commit that isn't Release's")
    if read is Read.COULDNT_CHECK:
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=COULDNT_READ)
    return GitHubAnswer(ASKED, Read.THE_ANSWER, commit_in(body, "head", WHAT))
