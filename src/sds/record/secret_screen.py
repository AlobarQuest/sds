"""The record's screen: an entry that holds a secret's shape is never added (rule 23).

It screens every string in the row that `row_of` gives, so a field added to an entry later is
screened too. `sds.checks.secret_shapes` is the one list of shapes.
"""

from collections.abc import Iterator, Mapping
from datetime import datetime

from sds.checks.secret_shapes import kinds_in, redacted
from sds.orchestrator.entries import Entry
from sds.record.errors import CantBeKeptError, SecretInEntryError
from sds.record.rows import about, row_of


def screen(entry: Entry) -> None:
    """Raises on an entry that holds a secret's shape. No message repeats what it holds."""
    try:
        row = row_of(entry)
    except CantBeKeptError as error:
        # Its message repeats the entry's work, which can hold a secret.
        raise CantBeKeptError(redacted(str(error))) from None
    kinds = dict.fromkeys(kind for text in texts_in(row) for kind in kinds_in(text))
    if kinds:
        shapes = ", ".join(kinds)
        raise SecretInEntryError(f"{redacted(about(entry))}, holds a secret's shape: {shapes}")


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
