"""The app's reply to a running-commit read, checked before it's used (rule 30).

The model names one field every app gives (D-142), written once in this file's constant,
holding the full 40-character id of the commit the app runs. The reply is reported only when its
status is 200 and its body is one JSON object, with each key named once at every depth and no
constant JSON doesn't have (`NaN`, `Infinity`), whose field holds text matching `COMMIT`. Other
fields are ignored, whatever they hold. Everything else is couldn't check.

Any status but 200 is couldn't check, even when its body holds the field. That includes 503:
whether Release may take the commit from an app that answers it's unhealthy is open, left for when
Release's health check is scoped, so until that's settled a 503 is couldn't check.

No reason repeats the app's text: a reason names the status, or what's wrong with the body.
"""

import json
from typing import Final

from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.outbound import Reply
from sds.modules.running_commit.answers import Report, RunningCommitAnswer

# The one place the field's name is written; every other file imports it.
REVISION_KEY: Final = "revision"
OK: Final = 200


def answer_from(reply: Reply) -> RunningCommitAnswer:
    """What the app's reply comes to."""
    if reply.status != OK:
        return _couldnt_check(f"the app answered {reply.status}, not {OK}")
    body = _object_from(reply.body)
    if body is None:
        return _couldnt_check("the app's reply isn't one JSON object with each key named once")
    if REVISION_KEY not in body:
        return _couldnt_check("the app's reply doesn't hold the field the model names")
    commit = body[REVISION_KEY]
    if type(commit) is not str or COMMIT.fullmatch(commit) is None:
        return _couldnt_check("the app's reply doesn't give a commit as 40 lowercase hex")
    return RunningCommitAnswer(Report.REPORTED, commit=commit)


def _object_from(body: bytes) -> dict[str, object] | None:
    """The one JSON object `body` holds, or none."""
    try:
        parsed = json.loads(body, parse_constant=_refuse_constant, object_pairs_hook=_once_each)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't JSON (UnicodeDecodeError is a ValueError), names a key
        # twice, or nests too deep to read is couldn't check, which the caller gives. The error's
        # own text can repeat the app's, so it isn't kept.
        return None
    return parsed if type(parsed) is dict else None


def _refuse_constant(constant: str) -> object:
    raise ValueError(f"{constant} isn't a JSON number")


def _once_each(pairs: list[tuple[str, object]]) -> dict[str, object]:
    body = dict(pairs)
    if len(body) != len(pairs):
        raise ValueError("a key is named twice")
    return body


def _couldnt_check(reason: str) -> RunningCommitAnswer:
    return RunningCommitAnswer(Report.COULDNT_CHECK, reason=reason)
