"""The one JSON object a body from outside SDS holds (rule 30): each key named once in every object
at every depth, and no constant JSON doesn't have (`NaN`, `Infinity`). Anything else is no object,
which each caller answers as its own couldn't check or refusal.

It imports nothing from SDS, so any part can import it and stay light.
"""

import json
from typing import NoReturn


def object_from(given: str | bytes) -> dict[str, object] | None:
    """The body's one JSON object, naming each key once; otherwise None."""
    try:
        parsed = json.loads(given, object_pairs_hook=_once_each, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't one JSON object (UnicodeDecodeError is a ValueError) or
        # nests too deep to read is no object, which the caller gives as its couldn't check. The
        # error's own text can repeat the body, so it isn't kept.
        return None
    return parsed if type(parsed) is dict else None


def _once_each(pairs: list[tuple[str, object]]) -> dict[str, object]:
    given = dict(pairs)
    if len(given) != len(pairs):
        raise ValueError("a JSON object names a key twice")
    return given


def _refuse_constant(_: str) -> NoReturn:
    raise ValueError("a constant JSON doesn't have")
