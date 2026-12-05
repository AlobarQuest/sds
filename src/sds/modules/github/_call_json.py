"""The JSON a call's text is written in, and a strict read of it, for this module's calls and reads.

Each read raises `CouldntCheck` with a fixed reason that names what was read, such as "the files
read" or "the lock file", and never repeats the text.
"""

import json
from collections.abc import Mapping

from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import COMMIT


def json_object(text: object, what: str) -> dict[str, object]:
    """The one JSON object `text` holds: no constant such as NaN, and no key given twice."""
    if type(text) is not str:
        raise CouldntCheck(f"{what} isn't text")
    try:
        body = json.loads(text, parse_constant=_refuse_constant, object_pairs_hook=_once_each)
    except (ValueError, RecursionError):
        # Not swallowed: text that isn't JSON, or is nested past what can be read, is couldn't
        # check, with this reason. The error's own message may repeat the text, so it isn't kept.
        raise CouldntCheck(f"{what} isn't JSON of the shape it's written in") from None
    if type(body) is not dict:
        raise CouldntCheck(f"{what} isn't a JSON object")
    return body


def commit_in(body: dict[str, object], key: str, what: str) -> str:
    value = body[key]
    if type(value) is not str or COMMIT.fullmatch(value) is None:
        raise CouldntCheck(f"the {key} in {what} isn't a commit")
    return value


def text_of(body: Mapping[str, object]) -> str:
    """The text of `body`, the same for the same body."""
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _refuse_constant(constant: str) -> object:
    raise ValueError(f"{constant} isn't a JSON number")


def _once_each(pairs: list[tuple[str, object]]) -> dict[str, object]:
    body = dict(pairs)
    if len(body) != len(pairs):
        raise ValueError("a key is given twice")
    return body
