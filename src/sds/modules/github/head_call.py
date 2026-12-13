"""The head read as a call: what a stage asks the GitHub module, and what the module replies.

A stage asks for the commit the member's default branch points at, in a module call to
`files_changed_call.MODULE`. A call's ask and a reply's data are text, so each is a JSON object.
Which repository is the station's. The read has two shapes. Release and Watch and report ask about
a commit they hold: the ask holds that `commit` and nothing else, the module ignores it except to
echo it, and the reply holds that `commit`. Make asks with none, to learn the commit it starts its
round on: the ask is an empty object, and the reply holds no `commit`. Either reply holds the
read's `answer` by its value and, only when that answer is the answer, the `head`. It never holds
a branch's name or the read's reason, so none of GitHub's words reaches the record through it
(rule 23). The same answer gives the same text.

`asked_either` gives the station the commit an ask names, or None for the ask with none.
`read_reply` and `read_reply_no_commit` give the head; neither compares it with a commit. Each is
strict about its own shape (rule 30): text of any other shape, including the other shape's reply,
an answer of not there, which the head read never gives, and, for `read_reply`, a commit other than
the one expected raise `CouldntCheck`, with a reason in fixed words that never repeats the reply. A
reply of couldn't check gives couldn't check, with `COULDNT_READ`.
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


def ask(commit: str) -> str:
    """The ask for the default branch's head, about `commit`. Anything but a commit is refused with
    `ValueError`."""
    return compact_text({"commit": a_commit(commit)})


def ask_no_commit() -> str:
    """The ask for the default branch's head, about no commit."""
    return compact_text({})


def asked(text: str) -> str:
    """The commit an ask names, for the module that's asked. Anything but the shape `ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    commit = asked_either(text)
    if commit is None:
        raise ValueError("the ask's keys aren't the head read's")
    return commit


def asked_either(text: object) -> str | None:
    """The commit an ask names, or None for the ask `ask_no_commit` writes. Anything but those two
    shapes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if not body:
            return None
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the head read's")
        return commit_in(body, "commit", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(commit: str, read: GitHubAnswer[str]) -> str:
    """The reply's text for the head read about `commit`. Anything but a head read's answer, and
    an answer of not there, are refused with `ValueError`."""
    return compact_text({"commit": a_commit(commit), **_written(read)})


def reply_no_commit(read: GitHubAnswer[str]) -> str:
    """The reply's text for the head read about no commit, refused as `reply` refuses."""
    return compact_text(_written(read))


def _written(read: GitHubAnswer[str]) -> dict[str, object]:
    if type(read) is not GitHubAnswer:
        raise ValueError("a head read's reply holds a read's answer")
    if read.answer is Read.NOT_THERE:
        raise ValueError("the head read never gives not there")
    written: dict[str, object] = {"answer": read.answer.value}
    if read.answer is Read.THE_ANSWER:
        written["head"] = a_commit(read.value)
    return written


def read_reply(text: object, commit: str) -> GitHubAnswer[str]:
    """The head read in a reply's text, which is expected to be about `commit`."""
    a_commit(commit)
    body = json_object(text, WHAT)
    read = _answer_in(body, ASK_KEYS)
    if commit_in(body, "commit", WHAT) != commit:
        raise CouldntCheck("the reply is about a commit that isn't Release's")
    return _head_read(body, read)


def read_reply_no_commit(text: object) -> GitHubAnswer[str]:
    """The head read in a reply's text, which is expected to be about no commit."""
    body = json_object(text, WHAT)
    return _head_read(body, _answer_in(body, frozenset()))


def _answer_in(body: dict[str, object], asked_keys: frozenset[str]) -> Read:
    """The read's answer in `body`, whose keys are `asked_keys`, the answer, and the head only for
    the answer."""
    said = body.get("answer")
    read = next((each for each in Read if each.value == said), None)
    if type(said) is not str or read is None:
        raise CouldntCheck("the reply's answer isn't a read's answer")
    if read is Read.NOT_THERE:
        raise CouldntCheck("the reply says not there, which the head read never gives")
    head = {"head"} if read is Read.THE_ANSWER else set()
    if set(body) != asked_keys | {"answer"} | head:
        raise CouldntCheck("the reply's keys aren't the head read's for its answer")
    return read


def _head_read(body: dict[str, object], read: Read) -> GitHubAnswer[str]:
    if read is Read.COULDNT_CHECK:
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=COULDNT_READ)
    return GitHubAnswer(ASKED, Read.THE_ANSWER, commit_in(body, "head", WHAT))
