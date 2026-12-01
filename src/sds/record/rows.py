"""An entry as a row, and a row as an entry. Neither gives back less than it was given.

Each table of entries has its own `Rows`: its kinds, and the columns that say what an entry is
about. Every row also holds its kind, its name, its actor, its time, and its body.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.stages import Stage
from sds.record.bodies import KINDS, MEMBER_KINDS, Common, Kind, MemberCommon
from sds.record.errors import CantBeKeptError, UnknownKindError, UnreadableEntryError
from sds.record.fields import FieldError, Fields
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.times import is_same_time, moment_of, time_at, zone_of

COLUMNS = ("name", "by_kind", "by_name", "at", "zone")
WRONG = (
    ArithmeticError,
    AttributeError,
    LookupError,
    OSError,
    RecursionError,
    TypeError,
    ValueError,
)

Place = Mapping[str, object]


@dataclass(frozen=True)
class Rows[C, E: Entry | MemberEntry]:
    """One table's rows.

    `place` names the columns that say what an entry is about. `place_of` gives them from an
    entry, and `common_of` reads them back with the entry's actor and time. `whose` and `where`
    name a place for a message: `whose` can repeat text that the entry holds, and `where` never
    does.
    """

    kinds: Mapping[type[E], Kind[C, E]]
    place: tuple[str, ...]
    place_of: Callable[[E], dict[str, object]]
    common_of: Callable[[Fields, Actor, datetime], C]
    whose: Callable[[Place], str]
    where: Callable[[Place], str]

    def check_kind(self, entry: object) -> None:
        """A kind that isn't listed is refused, and so is one made from a listed kind."""
        if type(entry) not in self.kinds:
            raise UnknownKindError(f"the record has no such kind of entry: {type(entry).__name__}")

    def about(self, entry: E) -> str:
        return f"{self.whose(self.place_of(entry))}: {self.plainly(entry)}"

    def plainly(self, entry: E) -> str:
        """Names the entry from nothing that it holds as text."""
        return f"{type(entry).__name__}{self.where(self.place_of(entry))}"

    def row_of(self, entry: E) -> dict[str, object]:
        """Refuses an entry that the row wouldn't give back equal to it."""
        self.check_kind(entry)
        try:
            row = self._row_of(entry)
            kept = self.entry_of(row | {"number": 0, "body": json.loads(json.dumps(row["body"]))})
            if is_same_entry(kept, entry):
                return row
        except (*WRONG, UnreadableEntryError) as error:
            # The error can repeat what the entry holds.
            raise CantBeKeptError(f"{self.about(entry)}, can't be kept: {_why(error)}") from None
        raise CantBeKeptError(f"{self.about(entry)}, can't be kept: it wouldn't come back equal")

    def _row_of(self, entry: E) -> dict[str, object]:
        return {
            **self.place_of(entry),
            "kind": type(entry).__name__,
            "name": entry.name,
            "by_kind": entry.by.kind.value,
            "by_name": entry.by.name,
            "at": moment_of(entry.at),
            "zone": zone_of(entry.at),
            "body": self.kinds[type(entry)].body(entry),
        }

    def entry_of(self, row: Mapping[str, object]) -> E:
        what = f"{self.whose(row)}: entry {row['number']}"
        kind = next((kind for kind in self.kinds if kind.__name__ == row["kind"]), None)
        if kind is None:
            raise UnreadableEntryError(f"{what} is of a kind that isn't known")
        what = f"{what}, {kind.__name__}{self.where(row)},"
        try:
            entry = self._entry_of(kind, row)
            if (entry.name, zone_of(entry.at)) == (row["name"], row["zone"]):
                return entry
        except WRONG as error:
            # The error can repeat what the entry holds.
            raise UnreadableEntryError(f"{what} can't be read: {_why(error)}") from None
        raise UnreadableEntryError(f"{what} can't be read whole")

    def _entry_of(self, kind: type[E], row: Mapping[str, object]) -> E:
        columns = Fields({name: row[name] for name in (*self.place, *COLUMNS)})
        fields = Fields(row["body"])
        by = Actor(ActorKind(columns.text("by_kind")), columns.text("by_name"))
        at = time_at(columns.time("at"), columns.text("zone"))
        common = self.common_of(columns, by, at)
        entry = self.kinds[kind].entry(common, columns.text("name"), fields)
        fields.end()
        return entry


def is_same_entry(one: Entry | MemberEntry, other: Entry | MemberEntry) -> bool:
    """Equal, and its type and its time too, which `==` on an entry leaves out."""
    return type(one) is type(other) and one == other and is_same_time(one.at, other.at)


def _why(error: Exception) -> str:
    """Only this area's own messages are known to name a part and not repeat it."""
    own = isinstance(error, (FieldError, UnreadableEntryError))
    return str(error) if own else type(error).__name__


def _work_place(entry: Entry) -> dict[str, object]:
    return {"work": entry.work, "stage": entry.stage.value, "round": entry.round}


def _work_common(columns: Fields, by: Actor, at: datetime) -> Common:
    return Common(
        work=columns.text("work"),
        stage=Stage(columns.text("stage")),
        round=columns.number("round"),
        by=by,
        at=at,
    )


def _member_place(entry: MemberEntry) -> dict[str, object]:
    return {"client": entry.member.client, "member": entry.member.name}


def _member_common(columns: Fields, by: Actor, at: datetime) -> MemberCommon:
    member = MemberName(client=columns.text("client"), name=columns.text("member"))
    return MemberCommon(member=member, by=by, at=at)


WORK_ROWS: Rows[Common, Entry] = Rows(
    kinds=KINDS,
    place=("work", "stage", "round"),
    place_of=_work_place,
    common_of=_work_common,
    whose=lambda place: f"{place['work']}",
    where=lambda place: f" at {place['stage']}, round {place['round']}",
)
MEMBER_ROWS: Rows[MemberCommon, MemberEntry] = Rows(
    kinds=MEMBER_KINDS,
    place=("client", "member"),
    place_of=_member_place,
    common_of=_member_common,
    whose=lambda place: f"{place['client']}, {place['member']}",
    where=lambda place: "",
)

check_kind = WORK_ROWS.check_kind
about = WORK_ROWS.about
row_of = WORK_ROWS.row_of
entry_of = WORK_ROWS.entry_of


def rows_for(entry: object) -> Rows[Any, Any]:
    """The rows of the table that holds the entry's kind. Any other kind is refused by name."""
    if type(entry) in MEMBER_KINDS:
        return MEMBER_ROWS
    WORK_ROWS.check_kind(entry)
    return WORK_ROWS
