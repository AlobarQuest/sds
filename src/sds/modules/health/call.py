"""The health read as a call: what a stage asks the health module, and what it replies.

A stage asks whether a member's app answers its health check, in a module call to `MODULE`. A
call's ask and a reply's data are text, so each is a JSON object. The ask holds the `host` and
`path` the member's footprint keeps for the health check, and nothing else: the module reads only
the address its piece of work names (rule 25). The reply holds the same two and the read's
`answer` by its value. The same answer gives the same text.

A reply never holds a reason: a failed read's reason names the app's status, and a couldn't
check's names an error's type from the reader, and neither crosses the call. `read_reply` is
strict (rule 30) and never raises on the reply: text of any other shape, an unknown answer, keys
other than the three, and a host or path other than the ones asked give couldn't check, in fixed
words that never repeat the reply (rule 23). A couldn't check reply gives `COULDNT_READ`, so the
caller has one path for every couldn't check; a failed reply gives `FAILED_READ`.
"""

from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import address
from sds.modules.health.answers import HealthAnswer

MODULE: Final = "health"

HOST_KEY: Final = "host"
PATH_KEY: Final = "path"
ANSWER_KEY: Final = "answer"
ASK_KEYS: Final = frozenset({HOST_KEY, PATH_KEY})
REPLY_KEYS: Final = ASK_KEYS | {ANSWER_KEY}

FAILED_READ: Final = "the health module read a status other than 200"
COULDNT_READ: Final = "the health module couldn't check the read"
NOT_AN_OBJECT: Final = "the health reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the health reply doesn't hold a read's answer"
NOT_ITS_KEYS: Final = "the health reply's keys aren't a host, a path, and an answer"
NOT_ASKED: Final = "the health reply is about a host or path that wasn't asked"
REASONS: Final = frozenset({COULDNT_READ, NOT_AN_OBJECT, NOT_AN_ANSWER, NOT_ITS_KEYS, NOT_ASKED})


def ask(host: str, path: str) -> str:
    """The ask to read the health check of the app at `host` and `path`. A host or path that isn't
    one is refused with `ValueError`."""
    return compact_text(_asking(host, path))


def asked(text: str) -> tuple[str, str]:
    """The host and path an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a host and a path")
    return address(body[HOST_KEY], body[PATH_KEY])


def reply(host: str, path: str, answer: HealthAnswer) -> str:
    """The reply's text for the read at `host` and `path`. Anything but a health answer is refused
    with `ValueError`."""
    if type(answer) is not HealthAnswer:
        raise ValueError("a health reply holds a read's answer")
    return compact_text({**_asking(host, path), ANSWER_KEY: answer.answer.value})


def read_reply(text: object, host: str, path: str) -> HealthAnswer:
    """The read's answer in a reply's text, which is expected to be about `host` and `path`. A host
    or path that isn't one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(host, path)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return _couldnt_check(NOT_AN_OBJECT)
    answer = next((each for each in Answer if each.value == body.get(ANSWER_KEY)), None)
    if answer is None:
        return _couldnt_check(NOT_AN_ANSWER)
    if set(body) != REPLY_KEYS:
        return _couldnt_check(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return _couldnt_check(NOT_ASKED)
    if answer is Answer.COULDNT_CHECK:
        return _couldnt_check(COULDNT_READ)
    if answer is Answer.FAILED:
        return HealthAnswer(Answer.FAILED, reason=FAILED_READ)
    return HealthAnswer(Answer.PASSED)


def _asking(host: str, path: str) -> dict[str, str]:
    host, path = address(host, path)
    return {HOST_KEY: host, PATH_KEY: path}


def _couldnt_check(reason: str) -> HealthAnswer:
    return HealthAnswer(Answer.COULDNT_CHECK, reason=reason)
