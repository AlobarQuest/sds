"""The JSON a call's text is written in, and a strict read of it, for this module's calls and reads.

Each read raises `CouldntCheck` with a fixed reason that names what was read, such as "the files
read" or "the lock file", and never repeats the text.
"""

import json
from collections.abc import Mapping

from sds.checks.json_object import object_from
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import COMMIT


def json_object(text: object, what: str) -> dict[str, object]:
    """The one JSON object `text` holds: no constant such as NaN, and no key given twice."""
    if type(text) is not str:
        raise CouldntCheck(f"{what} isn't text")
    body = object_from(text)
    if body is None:
        raise CouldntCheck(f"{what} isn't one JSON object with each key named once")
    return body


def commit_in(body: dict[str, object], key: str, what: str) -> str:
    value = body[key]
    if type(value) is not str or COMMIT.fullmatch(value) is None:
        raise CouldntCheck(f"the {key} in {what} isn't a commit")
    return value


def text_of(body: Mapping[str, object]) -> str:
    """The text of `body`, the same for the same body."""
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
