"""The one JSON object a reply's body holds, as Change Manager reads each reply from outside it
(rule 30): each key named once, and no constant JSON doesn't have (`NaN`, `Infinity`). Anything
else is no object.

It imports nothing from SDS, so any of Change Manager's parts can import it and stay light.
"""

import json
from typing import Any, NoReturn


def object_from(body: bytes) -> dict[str, Any] | None:
    """The body's one JSON object, naming each key once; otherwise None."""
    try:
        given = json.loads(body, object_pairs_hook=once_each, parse_constant=refuse_constant)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't one JSON object is no object, which couldn't check.
        return None
    return given if type(given) is dict else None


def once_each(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A JSON object's pairs as a dict, refusing an object that names a key twice."""
    given = dict(pairs)
    if len(given) != len(pairs):
        raise ValueError("a JSON object names a key twice")
    return given


def refuse_constant(constant: str) -> NoReturn:
    """Refuses a constant JSON doesn't have."""
    raise ValueError(f"{constant} isn't JSON")
