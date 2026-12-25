"""What a read's reply never shows of an entry: the ID of a secret in the store, and the fingerprint
of a secret's value (rule 23). The record keeps both, since a rotation goes on from them, and a
person finds a secret by its name.

Only a rotation's steps (`sds.identity_and_secrets.rotation_call`) bring them into the record: a
step's ask and its reply are one JSON object each, whose IDs and fingerprints other entries repeat,
such as a stage's line or what a call may delete. `SHOWN_OF_A_STEP` is the one list of the fields
of a step that are shown. Any other field is left out, so one added later isn't shown until it's
listed there, and each text it held is replaced by `NOT_SHOWN` wherever else the work's entries hold
it. A step's reply that isn't one JSON object, as when a person stood in for the module, could hold
an ID anywhere, so none of it is shown.

A fingerprint of anything else, such as the proposal version a person approved, is shown.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.rotation_call import OUTCOME, ROTATION, SECRET, WHY
from sds.orchestrator.entries import Called, Entry, Replied
from sds.record.rows import row_of

SHOWN_OF_A_STEP: Final = frozenset({ROTATION, SECRET, OUTCOME, WHY})
NOT_SHOWN: Final = "(not shown)"
# The columns of a row that hold what an entry says. The rest say where it stands, who added it, and
# when, and hold no ID.
SAID: Final = ("name", "body")


def rows_shown(entries: Sequence[Entry]) -> list[dict[str, object]]:
    """Each entry of one work as its row, without what's never shown. The row's `at` is the moment
    in UTC; here it's in the entry's own zone, the same moment, beside the row's `zone`. Raises what
    `row_of` raises for an entry that can't be put in a row."""
    steps = {
        (entry.stage, entry.round, entry.name)
        for entry in entries
        if isinstance(entry, Called) and _is_a_step(entry.call.ask)
    }
    left_out: set[str] = set()
    rows: list[dict[str, object]] = []
    for entry in entries:
        shown = entry
        if (entry.stage, entry.round, entry.name) in steps:
            if isinstance(entry, Called):
                text, held = _shown_of(entry.call.ask)
                shown = replace(entry, call=replace(entry.call, ask=text))
                left_out |= held
            elif isinstance(entry, Replied):
                text, held = _shown_of(entry.reply.data)
                shown = replace(entry, reply=replace(entry.reply, data=text))
                left_out |= held
        rows.append(row_of(shown) | {"at": entry.at.isoformat()})
    if not left_out:
        return rows
    # A whole ID alone: one that's the start of a longer word is another's. The longest is first.
    any_of_them = "|".join(map(re.escape, sorted(left_out, key=len, reverse=True)))
    held_text = re.compile(rf"(?<![\w-])(?:{any_of_them})(?![\w-])")
    return [row | {key: _without(row[key], held_text) for key in SAID} for row in rows]


def _is_a_step(ask: str) -> bool:
    body = object_from(ask)
    return body is not None and ROTATION in body


def _shown_of(text: str) -> tuple[str, set[str]]:
    """What's shown of a step's ask or reply, and each text in the fields that aren't."""
    body = object_from(text)
    if body is None:
        return NOT_SHOWN, set()
    shown = {key: value for key, value in body.items() if key in SHOWN_OF_A_STEP}
    held = [value for key, value in body.items() if key not in SHOWN_OF_A_STEP]
    return compact_text(shown), {each for each in _texts_in(held) if each.strip()}


def _texts_in(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _texts_in(item)
    elif isinstance(value, Sequence):
        for item in value:
            yield from _texts_in(item)


def _without(value: object, held: re.Pattern[str]) -> object:
    """A row's value, with each text `held` finds in it replaced."""
    if isinstance(value, str):
        return held.sub(NOT_SHOWN, value)
    if isinstance(value, Mapping):
        return {key: _without(item, held) for key, item in value.items()}
    if isinstance(value, list):
        return [_without(item, held) for item in value]
    return value
