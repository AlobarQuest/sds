"""The answer form's body, read and checked with no form parser (rule 30).

The body is read under `MOST_BYTES`, counted as it arrives, so a longer one is refused before it's
held whole. It must be sent as `FORM_TYPE`, with no parameter but a UTF-8 charset, and be read by
`fields_of`, the one strict reader both of Change Manager's forms use: strict UTF-8, percent escapes
undone as strict UTF-8 too, and a strict parse, each field at most once and no other. Here the
fields are `FIELDS`, with a fingerprint and a choice present, and the choice one of `Choice`'s. A
blank reason is none, since a browser sends the reason's box empty when the person writes nothing.
`REASON` is the reason box's name on both forms.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import parse_qsl

from starlette.datastructures import Headers

from sds.change_manager.caller import Choice

FINGERPRINT: Final = "fingerprint"
CHOICE: Final = "choice"
REASON: Final = "reason"
FIELDS: Final = frozenset({FINGERPRINT, CHOICE, REASON})
FORM_TYPE: Final = "application/x-www-form-urlencoded"
UTF_8: Final = "charset=utf-8"
# The most an answer's body holds, in bytes: room for a reason at the instance's own cap, 64 KiB
# of UTF-8, with each byte escaped as three.
MOST_BYTES: Final = 200_000


@dataclass(frozen=True)
class Posted:
    """The answer the form gives: the fingerprint as posted, the choice, and the reason or none."""

    fingerprint: str
    choice: Choice
    reason: str | None = field(repr=False)


def is_a_form(headers: Headers) -> bool:
    """Whether the request names one content type, and it's `FORM_TYPE`, with no parameter but a
    UTF-8 charset, since the body is read as UTF-8."""
    given = headers.getlist("content-type")
    if len(given) != 1:
        return False
    named, *parameters = (part.strip().lower() for part in given[0].split(";"))
    return named == FORM_TYPE and parameters in ([], [UTF_8])


async def body_under_the_cap(chunks: AsyncIterator[bytes]) -> bytes | None:
    """The whole body, or None as soon as it's over `MOST_BYTES`, reading no more."""
    held = bytearray()
    async for chunk in chunks:
        held += chunk
        if len(held) > MOST_BYTES:
            return None
    return bytes(held)


def fields_of(body: bytes, fields: frozenset[str]) -> dict[str, str] | None:
    """The body's fields, or None for a body that isn't strict UTF-8, doesn't parse strictly,
    repeats a name, or names a field not in `fields`."""
    try:
        pairs = parse_qsl(
            body.decode("utf-8"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=len(fields),
        )
    except ValueError:
        # Not swallowed: a body that isn't UTF-8, or doesn't parse, isn't one of the forms.
        return None
    names = [name for name, _value in pairs]
    if len(set(names)) != len(names) or not set(names) <= fields:
        return None
    return dict(pairs)


def posted_answer(body: bytes) -> Posted | None:
    """The answer the body gives, or None for one that isn't an answer form."""
    given = fields_of(body, FIELDS)
    if given is None:
        return None
    if FINGERPRINT not in given or given.get(CHOICE) not in {one.value for one in Choice}:
        return None
    reason = given.get(REASON, "")
    return Posted(given[FINGERPRINT], Choice(given[CHOICE]), reason if reason.strip() else None)
