"""A strict read of the JSON a call's text is written in, for this module's calls and reads.

Each read raises `CouldntCheck` with a fixed reason that names what was read, such as "the files
read" or "the lock file", and never repeats the text. A reply of couldn't check may hold GitHub's
HTTP status as `status`, and nothing else of GitHub's (rule 23).
"""

from enum import Enum
from typing import Final

from sds.checks.json_object import object_from
from sds.modules.github.answers import CouldntCheck, is_http_status
from sds.modules.github.repository import COMMIT
from sds.modules.github.write_answers import GITHUBS_REASON


def json_object(text: object, what: str) -> dict[str, object]:
    """The one JSON object `text` holds: no constant such as NaN, and no key given twice."""
    if type(text) is not str:
        raise CouldntCheck(f"{what} isn't text")
    body = object_from(text)
    if body is None:
        raise CouldntCheck(f"{what} isn't one JSON object with each key named once")
    return body


STATUS: Final = "status"


def status_said(status: int | None) -> dict[str, object]:
    """The reply's `status` key for GitHub's HTTP status, or no key when there's none."""
    return {} if status is None else {STATUS: status}


def status_in(body: dict[str, object]) -> int | None:
    """GitHub's HTTP status in a reply of couldn't check, or None when it holds none."""
    if STATUS not in body:
        return None
    status = body[STATUS]
    if not is_http_status(status):
        raise CouldntCheck("the reply's status isn't an HTTP status")
    return status


def commit_in(body: dict[str, object], key: str, what: str) -> str:
    value = body[key]
    if type(value) is not str or COMMIT.fullmatch(value) is None:
        raise CouldntCheck(f"the {key} in {what} isn't a commit")
    return value


def case_in[E: Enum](said: object, cases: type[E], what: str) -> E:
    """The refusal's case of `cases` whose value `said` is."""
    case = next((each for each in cases if each.value == said), None)
    if type(said) is not str or case is None:
        raise CouldntCheck(f"the reply's case isn't one {what} gives when it's refused")
    return case


def githubs_reason_in(body: dict[str, object], *, githubs_own: bool) -> str | None:
    """GitHub's reason in a refusal's reply, which only a refusal for GitHub's own reason,
    `githubs_own`, may hold."""
    if "githubs_reason" not in body:
        return None
    if not githubs_own:
        raise CouldntCheck("the reply holds GitHub's reason for a case that isn't GitHub's")
    said = body["githubs_reason"]
    if type(said) is not str or GITHUBS_REASON.fullmatch(said) is None:
        raise CouldntCheck("the reply's GitHub's reason isn't short, plain, one-line text")
    return said
