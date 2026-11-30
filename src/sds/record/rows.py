"""An entry as a row, and a row as an entry. Neither gives back less than it was given."""

import json
from collections.abc import Mapping

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.stages import Stage
from sds.record.bodies import KINDS, Common
from sds.record.errors import CantBeKeptError, UnknownKindError, UnreadableEntryError
from sds.record.fields import FieldError, Fields
from sds.record.times import is_same_time, moment_of, time_at, zone_of

BY_NAME = {kind.__name__: kind for kind in KINDS}
COLUMNS = ("work", "stage", "round", "name", "by_kind", "by_name", "at", "zone")
WRONG = (
    ArithmeticError,
    AttributeError,
    LookupError,
    OSError,
    RecursionError,
    TypeError,
    ValueError,
)


def check_kind(entry: object) -> None:
    """An entry of a kind that isn't listed is refused, and so is one made from a listed kind."""
    if type(entry) not in KINDS:
        raise UnknownKindError(f"the record has no such kind of entry: {type(entry).__name__}")


def about(entry: Entry) -> str:
    return f"{entry.work}: {type(entry).__name__} at {entry.stage.value}, round {entry.round}"


def row_of(entry: Entry) -> dict[str, object]:
    """Refuses an entry that the row wouldn't give back equal to it."""
    check_kind(entry)
    try:
        row = _row_of(entry)
        kept = entry_of(row | {"number": 0, "body": json.loads(json.dumps(row["body"]))})
        if is_same_entry(kept, entry):
            return row
    except (*WRONG, UnreadableEntryError) as error:
        # The error can repeat what the entry holds.
        raise CantBeKeptError(f"{about(entry)}, can't be kept: {_why(error)}") from None
    raise CantBeKeptError(f"{about(entry)}, can't be kept: it wouldn't come back equal")


def _row_of(entry: Entry) -> dict[str, object]:
    return {
        "work": entry.work,
        "kind": type(entry).__name__,
        "stage": entry.stage.value,
        "round": entry.round,
        "name": entry.name,
        "by_kind": entry.by.kind.value,
        "by_name": entry.by.name,
        "at": moment_of(entry.at),
        "zone": zone_of(entry.at),
        "body": KINDS[type(entry)].body(entry),
    }


def entry_of(row: Mapping[str, object]) -> Entry:
    what = f"{row['work']}: entry {row['number']}"
    kind = BY_NAME.get(str(row["kind"]))
    if kind is None:
        raise UnreadableEntryError(f"{what} is of a kind that isn't known")
    what = f"{what}, {kind.__name__} at {row['stage']}, round {row['round']},"
    try:
        entry = _entry_of(kind, row)
        if (entry.name, zone_of(entry.at)) == (row["name"], row["zone"]):
            return entry
    except WRONG as error:
        # The error can repeat what the entry holds.
        raise UnreadableEntryError(f"{what} can't be read: {_why(error)}") from None
    raise UnreadableEntryError(f"{what} can't be read whole")


def _entry_of(kind: type[Entry], row: Mapping[str, object]) -> Entry:
    columns = Fields({name: row[name] for name in COLUMNS})
    fields = Fields(row["body"])
    common = Common(
        work=columns.text("work"),
        stage=Stage(columns.text("stage")),
        round=columns.number("round"),
        by=Actor(ActorKind(columns.text("by_kind")), columns.text("by_name")),
        at=time_at(columns.time("at"), columns.text("zone")),
    )
    entry = KINDS[kind].entry(common, columns.text("name"), fields)
    fields.end()
    return entry


def is_same_entry(one: Entry, other: Entry) -> bool:
    """Equal, and its type and its time too, which `==` on an entry leaves out."""
    return type(one) is type(other) and one == other and is_same_time(one.at, other.at)


def _why(error: Exception) -> str:
    """Only this area's own messages are known to name a part and not repeat it."""
    own = isinstance(error, (FieldError, UnreadableEntryError))
    return str(error) if own else type(error).__name__
