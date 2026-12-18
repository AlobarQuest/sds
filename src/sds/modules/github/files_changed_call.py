"""The files read as a call: what Verify asks the GitHub module, and what the module replies.

Verify asks for the files a candidate's commit changed from its base, in a module call to `MODULE`.
A call's ask and a reply's data are text, so each is a JSON object. The ask holds `base` and
`commit`. The reply holds the `base` and `commit` compared, the read's `answer` by its value, and,
only when that answer is the answer, the `paths`, sorted, so the same read gives the same text.

`read_reply` is strict. Text of any other shape, an answer of not there, which the files read never
gives, and a base or commit other than the ones Verify expects are each couldn't check, with a
reason in fixed words that never repeats the reply (rules 23 and 30). A reply of couldn't check
holds no reason, so none of GitHub's words reaches the record through it; only GitHub's HTTP
status, where GitHub answered with one, so an alert can say it.
"""

from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import STATUS, commit_in, json_object, status_in, status_said
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.repository import a_commit

MODULE: Final = "github"
WHAT: Final = "the files read"
ASKED: Final = "the files the candidate's commit changed from its base"
COULDNT_READ: Final = "the GitHub module couldn't check the files read"

ASK_KEYS: Final = frozenset({"base", "commit"})
REPLY_KEYS: Final = frozenset({"base", "commit", "answer"})
WITH_PATHS: Final = REPLY_KEYS | {"paths"}
WITH_STATUS: Final = REPLY_KEYS | {STATUS}


def ask(base: str, commit: str) -> str:
    """The ask for the files `commit` changed from `base`. Anything but two commits is refused with
    `ValueError`."""
    return compact_text({"base": a_commit(base), "commit": a_commit(commit)})


def asked(text: str) -> tuple[str, str]:
    """The base and commit an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the files read's")
        return commit_in(body, "base", WHAT), commit_in(body, "commit", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(base: str, commit: str, read: GitHubAnswer[frozenset[str]]) -> str:
    """The reply's text for the files read of `base` and `commit`. An answer of not there, and a
    path that's blank or isn't text, are refused with `ValueError`."""
    compared: dict[str, object] = {
        "base": a_commit(base),
        "commit": a_commit(commit),
        "answer": read.answer.value,
    }
    if read.answer is Read.NOT_THERE:
        raise ValueError("the files read never gives not there")
    if read.answer is Read.COULDNT_CHECK:
        return compact_text(compared | status_said(read.status))
    paths = read.value or frozenset()
    if any(type(path) is not str or not path.strip() for path in paths):
        raise ValueError("a path in the files read is blank or isn't text")
    return compact_text(compared | {"paths": sorted(paths)})


def read_reply(text: object, base: str, commit: str) -> GitHubAnswer[frozenset[str]]:
    """The files read in a reply's text, which is expected to compare `base` and `commit`."""
    a_commit(base)
    a_commit(commit)
    try:
        return GitHubAnswer(ASKED, Read.THE_ANSWER, _paths_in(text, base, commit))
    except CouldntCheck as refused:
        # Not swallowed: a reply that can't be read is couldn't check, with this fixed reason.
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=str(refused), status=refused.status)


def _paths_in(text: object, base: str, commit: str) -> frozenset[str]:
    body = json_object(text, WHAT)
    said = body.get("answer")
    read = next((each for each in Read if each.value == said), None)
    if type(said) is not str or read is None:
        raise CouldntCheck("the reply's answer isn't a read's answer")
    keys = {Read.THE_ANSWER: (WITH_PATHS,), Read.COULDNT_CHECK: (REPLY_KEYS, WITH_STATUS)}
    if set(body) not in keys.get(read, (REPLY_KEYS,)):
        raise CouldntCheck("the reply's keys aren't the files read's for its answer")
    if (commit_in(body, "base", WHAT), commit_in(body, "commit", WHAT)) != (base, commit):
        raise CouldntCheck("the reply compares a base or commit that isn't the candidate's")
    if read is Read.NOT_THERE:
        raise CouldntCheck("the reply says not there, which the files read never gives")
    if read is Read.COULDNT_CHECK:
        raise CouldntCheck(COULDNT_READ, status=status_in(body))
    return _paths(body["paths"])


def _paths(listed: object) -> frozenset[str]:
    if type(listed) is not list:
        raise CouldntCheck("the reply's paths aren't a list")
    if any(type(path) is not str or not path.strip() for path in listed):
        raise CouldntCheck("a path in the reply is blank or isn't text")
    paths = frozenset(listed)
    if len(paths) != len(listed):
        raise CouldntCheck("the reply lists a path twice")
    return paths
