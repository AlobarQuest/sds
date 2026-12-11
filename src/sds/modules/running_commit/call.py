"""The running-commit read as a call: what Release asks the running-commit module, and what it
replies.

Release asks for the commit a member's app reports it runs, in a module call to `MODULE`. A call's
ask and a reply's data are text, so each is a JSON object. The ask holds the `host` and `path` the
member's footprint keeps for the read, and nothing else: the module reads only the address its
piece of work names (rule 25). The reply holds the same two, the read's `answer` by its value, and,
only when reported, the `commit`. The same answer gives the same text.

A reply never holds a couldn't check's reason, which names an error's type from the reader.
`read_reply` gives the commit the app reported and compares it with nothing. It's strict (rule
30) and never raises on the reply: text of any other shape, an unknown answer, the wrong keys for
its answer, a host or path other than the ones asked, and a commit that isn't 40 lowercase hex
give couldn't check, in fixed words that never repeat the reply (rule 23). A couldn't check reply
gives `COULDNT_READ`, so the caller has one path for every couldn't check.
"""

from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.outbound import HOST, PATH
from sds.modules.running_commit.answers import Report, RunningCommitAnswer

MODULE: Final = "running-commit"

HOST_KEY: Final = "host"
PATH_KEY: Final = "path"
ANSWER_KEY: Final = "answer"
COMMIT_KEY: Final = "commit"
ASK_KEYS: Final = frozenset({HOST_KEY, PATH_KEY})
REPLY_KEYS: Final = ASK_KEYS | {ANSWER_KEY}
WITH_COMMIT: Final = REPLY_KEYS | {COMMIT_KEY}

COULDNT_READ: Final = "the running-commit module couldn't check the read"
NOT_AN_OBJECT: Final = "the running-commit reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the running-commit reply doesn't hold a read's answer"
NOT_ITS_KEYS: Final = "the running-commit reply's keys aren't the read's for its answer"
NOT_ASKED: Final = "the running-commit reply is about a host or path that wasn't asked"
NOT_A_COMMIT: Final = "the running-commit reply doesn't give a commit as 40 lowercase hex"
REASONS: Final = frozenset(
    {COULDNT_READ, NOT_AN_OBJECT, NOT_AN_ANSWER, NOT_ITS_KEYS, NOT_ASKED, NOT_A_COMMIT}
)


def ask(host: str, path: str) -> str:
    """The ask to read the commit the app at `host` and `path` reports. A host or path that isn't
    one is refused with `ValueError`."""
    return compact_text(_asking(host, path))


def asked(text: str) -> tuple[str, str]:
    """The host and path an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a host and a path")
    host, path = body[HOST_KEY], body[PATH_KEY]
    if type(host) is not str or type(path) is not str:
        raise ValueError("the ask's host and path aren't text")
    _asking(host, path)
    return host, path


def reply(host: str, path: str, answer: RunningCommitAnswer) -> str:
    """The reply's text for the read at `host` and `path`. Anything but a running-commit answer is
    refused with `ValueError`."""
    if type(answer) is not RunningCommitAnswer:
        raise ValueError("a running-commit reply holds a read's answer")
    written: dict[str, object] = {**_asking(host, path), ANSWER_KEY: answer.answer.value}
    if answer.answer is Report.REPORTED:
        written[COMMIT_KEY] = answer.commit
    return compact_text(written)


def read_reply(text: object, host: str, path: str) -> RunningCommitAnswer:
    """The read's answer in a reply's text, which is expected to be about `host` and `path`. A host
    or path that isn't one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(host, path)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return _couldnt_check(NOT_AN_OBJECT)
    report = next((each for each in Report if each.value == body.get(ANSWER_KEY)), None)
    if report is None:
        return _couldnt_check(NOT_AN_ANSWER)
    if set(body) != (WITH_COMMIT if report is Report.REPORTED else REPLY_KEYS):
        return _couldnt_check(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return _couldnt_check(NOT_ASKED)
    if report is Report.COULDNT_CHECK:
        return _couldnt_check(COULDNT_READ)
    commit = body[COMMIT_KEY]
    if type(commit) is not str or COMMIT.fullmatch(commit) is None:
        return _couldnt_check(NOT_A_COMMIT)
    return RunningCommitAnswer(Report.REPORTED, commit=commit)


def _asking(host: str, path: str) -> dict[str, str]:
    if type(host) is not str or HOST.fullmatch(host) is None:
        raise ValueError("a host is a lowercase DNS name, with no port")
    if type(path) is not str or PATH.fullmatch(path) is None:
        raise ValueError("a path starts with / and holds only a URL path's characters")
    return {HOST_KEY: host, PATH_KEY: path}


def _couldnt_check(reason: str) -> RunningCommitAnswer:
    return RunningCommitAnswer(Report.COULDNT_CHECK, reason=reason)
