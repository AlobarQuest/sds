"""The record's screen: an entry that holds a secret's shape is never added (rule 23).

It screens every string in the row that its table's `row_of` gives, so a field added to an entry
later is screened too, and so is a kind added later, of either table. `sds.checks.secret_shapes` is
the one list of shapes.

No message here repeats what the entry is about, such as its work or its member: `redacted` replaces
only what a shape matches, and a private key's text runs on past its header.
"""

from collections.abc import Iterator, Mapping
from datetime import datetime

from sds.checks.secret_shapes import kinds_in
from sds.orchestrator.entries import Entry
from sds.record.errors import CantBeKeptError, SecretInEntryError
from sds.record.member_entries import MemberEntry
from sds.record.rows import rows_for


def screen(entry: Entry | MemberEntry) -> None:
    """Raises on an entry that holds a secret's shape. No message repeats what it holds."""
    rows = rows_for(entry)
    what = rows.plainly(entry)
    try:
        row = rows.row_of(entry)
    except CantBeKeptError as error:
        if kinds_in(str(error)):
            # Its message names what the entry is about, which holds the shape.
            raise CantBeKeptError(f"{what} can't be kept") from None
        raise
    kinds = tuple(dict.fromkeys(kind for text in texts_in(row) for kind in kinds_in(text)))
    if kinds:
        raise SecretInEntryError(f"{what} holds a secret's shape: {', '.join(kinds)}", kinds)


def texts_in(value: object) -> Iterator[str]:
    """Every string in a row's value, at any depth. A value of a type it doesn't know is refused."""
    match value:
        case str():
            yield value
        case Mapping():
            for key, part in value.items():
                yield from texts_in(key)
                yield from texts_in(part)
        case list() | tuple():
            for part in value:
                yield from texts_in(part)
        case int() | float() | datetime() | None:
            return
        case _:
            raise CantBeKeptError(f"the screen can't read a {type(value).__name__} in a row")
