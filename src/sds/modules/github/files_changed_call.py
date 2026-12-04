"""The files read as a call: what Verify asks the GitHub module, and what the module replies.

Verify asks for the files a candidate's commit changed from its base, in a module call to `MODULE`.
A call's ask and a reply's data are text, so each is a JSON object. The ask holds `base` and
`commit`. The reply holds the `base` and `commit` compared, the read's `answer` by its value, and,
only when that answer is the answer, the `paths`, sorted, so the same read gives the same text.

`read_reply` is strict. Text of any other shape, an answer of not there, which the files read never
gives, and a base or commit other than the ones Verify expects are each couldn't check, with a
reason in fixed words that never repeats the reply (rules 23 and 30). A reply of couldn't check
holds no reason, so none of GitHub's words reaches the record through it.
"""

import json
from collections.abc import Mapping
from typing import Final

from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.repository import COMMIT, a_commit

MODULE: Final = "github"
ASKED: Final = "the files the candidate's commit changed from its base"
COULDNT_READ: Final = "the GitHub module couldn't check the files read"

ASK_KEYS: Final = frozenset({"base", "commit"})
REPLY_KEYS: Final = frozenset({"base", "commit", "answer"})
WITH_PATHS: Final = REPLY_KEYS | {"paths"}


def ask(base: str, commit: str) -> str:
    """The ask for the files `commit` changed from `base`. Anything but two commits is refused with
    `ValueError`."""
    return _text({"base": a_commit(base), "commit": a_commit(commit)})


def asked(text: str) -> tuple[str, str]:
    """The base and commit an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = _object(text)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the files read's")
        return _commit(body, "base"), _commit(body, "commit")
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
        return _text(compared)
    paths = read.value or frozenset()
    if any(type(path) is not str or not path.strip() for path in paths):
        raise ValueError("a path in the files read is blank or isn't text")
    return _text(compared | {"paths": sorted(paths)})


def read_reply(text: object, base: str, commit: str) -> GitHubAnswer[frozenset[str]]:
    """The files read in a reply's text, which is expected to compare `base` and `commit`."""
    a_commit(base)
    a_commit(commit)
    try:
        return GitHubAnswer(ASKED, Read.THE_ANSWER, _paths_in(text, base, commit))
    except CouldntCheck as refused:
        # Not swallowed: a reply that can't be read is couldn't check, with this fixed reason.
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=str(refused))


def _paths_in(text: object, base: str, commit: str) -> frozenset[str]:
    body = _object(text)
    said = body.get("answer")
    read = next((each for each in Read if each.value == said), None)
    if type(said) is not str or read is None:
        raise CouldntCheck("the reply's answer isn't a read's answer")
    if set(body) != (WITH_PATHS if read is Read.THE_ANSWER else REPLY_KEYS):
        raise CouldntCheck("the reply's keys aren't the files read's for its answer")
    if (_commit(body, "base"), _commit(body, "commit")) != (base, commit):
        raise CouldntCheck("the reply compares a base or commit that isn't the candidate's")
    if read is Read.NOT_THERE:
        raise CouldntCheck("the reply says not there, which the files read never gives")
    if read is Read.COULDNT_CHECK:
        raise CouldntCheck(COULDNT_READ)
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


def _commit(body: dict[str, object], key: str) -> str:
    value = body[key]
    if type(value) is not str or COMMIT.fullmatch(value) is None:
        raise CouldntCheck(f"the {key} in the files read isn't a commit")
    return value


def _object(text: object) -> dict[str, object]:
    if type(text) is not str:
        raise CouldntCheck("the files read isn't text")
    try:
        body = json.loads(text, parse_constant=_refuse_constant, object_pairs_hook=_once_each)
    except (ValueError, RecursionError):
        # Not swallowed: text that isn't JSON, or is nested past what can be read, is couldn't
        # check, with this reason. The error's own message may repeat the text, so it isn't kept.
        raise CouldntCheck("the files read isn't JSON of the shape it's written in") from None
    if type(body) is not dict:
        raise CouldntCheck("the files read isn't a JSON object")
    return body


def _refuse_constant(constant: str) -> object:
    raise ValueError(f"{constant} isn't a JSON number")


def _once_each(pairs: list[tuple[str, object]]) -> dict[str, object]:
    body = dict(pairs)
    if len(body) != len(pairs):
        raise ValueError("a key is given twice")
    return body


def _text(body: Mapping[str, object]) -> str:
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
