"""One person's act on work, at the place where it stands: the client's cancel, the Warden's close,
the Warden's retry, and the Warden's lift of a hold share it (HQ decisions D-109, D-127, D-128, and
D-156).

An act arrives with the work's name, a signed login token, and when it arrived. The token is
checked first, and only a token the checker names the entry's one kind of person for is taken; then
the act's fields (rule 30), then the record is read, then whether the person may act on the work,
and then one entry is added, at the stage and round where the work stands, naming the person the
token checker names (rule 11). It touches nothing outside the record.

The read and the add are two acts, so between them the record can gain an entry that ends the
person's say, or another of the same act in the same place. The earlier entry in the record wins,
so the act reads the record again after its add, or after the record refuses it as another in the
same place, and answers from it: stored only when the record reads the work as this entry leaves it
(`Act.unstored`). Whether the person may act is asked at the act's checked time, both times, so an
act that reads a time limit reads it at the same time after its add as before it.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, fields
from datetime import datetime

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    ChecksALogin,
    bytes_over,
    fits_a_text_column,
    has_a_zone,
    holds_the_token,
    is_text,
    key_columns,
    refusal_of,
    refusal_of_adding,
    who_asked,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Cancelled, Closed, ConflictError, Entry
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stage_account import account_of
from sds.orchestrator.stages import FIRST
from sds.record.table import ENTRIES

KEY_COLUMNS = key_columns(ENTRIES, "entries_by_key")


@dataclass(frozen=True)
class Arrival:
    """An act as it arrives. Nothing here is checked until the act checks it."""

    work: str
    token: SecretValue = field(repr=False)
    at: datetime


@dataclass(frozen=True)
class Act:
    """What one act is. `name` is the act as an answer names it, and `ended_as` the `Place` field
    that holds its entry, which an answer names as well. `by` is the kind of person the token
    checker must name, the one kind the entry can be by. `may` gives None when the person may act
    on the work where it stands at the act's time, or the answer that refuses it, read from the same
    entries the act adds from; `cant` is the refusal for an entry the record won't take.

    The methods are a cancel's and a close's, whose entry holds where the work stands and what was
    done there (`sds.orchestrator.stage_account`). An act whose entry holds something else, or
    that `ended_as` doesn't hold, gives its own: the Warden's retry
    (`sds.orchestrator.retry_the_work`)."""

    name: str
    arrival: type[Arrival]
    entry: type[Entry]
    by: ActorKind
    may: Callable[[Place, Sequence[Entry], datetime], IntakeAnswer | None]
    ended_as: str
    cant: Refusal

    def __post_init__(self) -> None:
        if self.entry.by_whom != frozenset({self.by}):
            raise ValueError("an act is by the one kind of person its entry can be by")
        if self.ended_as not in {place_field.name for place_field in fields(Place)}:
            raise ValueError("an act's entry is held in a field of where the work stands")

    def made(self, place: Place, kept: Sequence[Entry], who: Actor, at: datetime) -> Entry:
        """The entry the act adds, at the stage and round where the work stands, with what was done
        there, built from `kept`, every entry about the work the read gave (D-151)."""
        if not issubclass(self.entry, (Cancelled, Closed)):
            raise TypeError("an act whose entry isn't a cancel or a close gives its own `made`")
        return self.entry(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=who,
            at=at,
            account=account_of(place, kept),
        )

    def screened(self, work: str, who: Actor, at: datetime) -> Entry:
        """The entry with the work's name as it arrived, screened against the key's columns before
        the record is read, and never stored: here, at the first stage."""
        return self.entry(work=work, stage=FIRST, round=1, by=who, at=at)

    def unstored(self, place: Place, entry: Entry, kept: Sequence[Entry]) -> str | None:
        """None when the record, read after the add, reads the work as `entry` leaves it; otherwise
        what it doesn't read. `kept` is every entry about the work that read gave."""
        if getattr(place, self.ended_as) == entry:
            return None
        return f"the record doesn't read the work as {self.ended_as}"

    def lost(self, place: Place, entry: Entry, kept: Sequence[Entry]) -> IntakeAnswer | None:
        """The answer that refuses `entry`, which the record doesn't read as stored, because
        something came in before it: whether the person may act on the work as it now stands. None
        when nothing there refuses it."""
        return self.may(place, kept, entry.at)


def take(act: Act, record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and
    an act refused because it lost the race, add an entry."""
    checked = _checked(act, checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    work, at, who = checked
    read = _read(record, work)
    if isinstance(read, IntakeAnswer):
        return read
    place, kept = read
    answer = act.may(place, kept, at)
    if answer is not None:
        return answer
    entry = act.made(place, kept, who, at)
    try:
        record.add(entry)
    except ConflictError:
        # Not swallowed: another of the same act took this place first, and the record says which.
        return _after_adding(act, record, entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, act.cant)
    return _after_adding(act, record, entry)


def _checked(
    act: Act, checker: ChecksALogin, arrived: object
) -> tuple[str, datetime, Actor] | IntakeAnswer:
    """The act's work, its time, and who made it, checked token first; or the answer that refuses
    it."""
    # Only the act's own arrival is taken, never another act's.
    if type(arrived) is not act.arrival or not isinstance(arrived, Arrival):
        return refused(Refusal.NOT_A_REQUEST, f"it's a {type(arrived).__name__}")
    token, work, at = arrived.token, arrived.work, arrived.at
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_A_REQUEST, "its login token isn't a secret's value")
    who = who_asked(checker, token, expects=act.by)
    if isinstance(who, IntakeAnswer):
        return who
    if not is_text(work):
        return refused(Refusal.NOT_A_REQUEST, "its name is wrong or blank")
    if not (type(at) is datetime and has_a_zone(at)):
        return refused(Refusal.NOT_A_REQUEST, "its time is wrong or blank")
    if bytes_over(work, KEY_TEXT_BYTES):
        return refused(Refusal.CANT_BE_KEPT, f"its name is over {KEY_TEXT_BYTES} bytes")
    if not fits_a_text_column(work):
        return refused(Refusal.CANT_BE_KEPT, "its name holds a character the record can't keep")
    if holds_the_token(token, work):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    refusal = refusal_of(act.screened(work, who, at), KEY_COLUMNS)
    if refusal is not None:
        return refusal
    return work, at, who


def _read(record: Record, work: str) -> tuple[Place, Sequence[Entry]] | IntakeAnswer:
    """Where the work stands, and every entry about it the record gave."""
    try:
        entries = record.entries(work)
        place = where_it_stands(work, entries)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat the work's name.
        return couldnt_check(f"the record couldn't be read: {type(error).__name__}")
    if not entries:
        return refused(Refusal.NO_SUCH_WORK)
    if place is None:
        return couldnt_check("the work hasn't entered the flow, so where it stands can't be read")
    return place, entries


def _after_adding(act: Act, record: Record, entry: Entry) -> IntakeAnswer:
    """Stored only when the record now reads the work as this entry leaves it."""
    read = _read(record, entry.work)
    if isinstance(read, IntakeAnswer):
        return couldnt_check(f"after the {act.name} was sent to the record, {read.reason}")
    place, kept = read
    unstored = act.unstored(place, entry, kept)
    if unstored is None:
        return STORED
    lost = act.lost(place, entry, kept)
    if lost is None:
        return couldnt_check(unstored)
    return lost
