"""The Warden's close: the Warden closes work that came to them (HQ decisions D-109 and D-128).

A close arrives with the work's name, the Warden's signed login token, and when it arrived. The
token is checked first, and only a token the checker names the Warden for is taken; then the
close's fields (rule 30), then the record is read, then whether the Warden may close the work
(`sds.orchestrator.closing`), and then one entry is added: a `Closed`, at the stage and round where
the work stands, naming the Warden the token checker names (rule 11). It adds no approval, no
answer, and no directive (rule 7), and touches nothing outside the record.

The read and the add are two acts, so between them the client can cancel the work, and another
close can come in. The earlier entry in the record wins, so the path reads the record again after
its add, or after the record refuses it as another close in the same place, and answers from it. A
close that came after a cancel is kept with no effect, and is refused by name.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from dataclasses import dataclass, field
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
from sds.orchestrator.closing import refusal_to_close
from sds.orchestrator.entries import Closed, ConflictError
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import FIRST
from sds.record.table import ENTRIES

KEY_COLUMNS = key_columns(ENTRIES, "entries_by_key")


@dataclass(frozen=True)
class CloseArrival:
    """A close as it arrives. Nothing here is checked until the path checks it."""

    work: str
    token: SecretValue = field(repr=False)
    at: datetime


def close_the_work(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    close refused because it lost the race to a cancel, add an entry."""
    checked = _checked(checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    close, who = checked
    place = _place(record, close.work)
    if isinstance(place, IntakeAnswer):
        return place
    answer = _may_close(place)
    if answer is not None:
        return answer
    entry = Closed(work=place.work, stage=place.stage, round=place.round, by=who, at=close.at)
    try:
        record.add(entry)
    except ConflictError:
        # Not swallowed: another close took this place first, and the record says which.
        return _after_adding(record, entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.CANT_CLOSE)
    return _after_adding(record, entry)


def _checked(checker: ChecksALogin, arrived: object) -> tuple[CloseArrival, Actor] | IntakeAnswer:
    """The close and the Warden who made it, checked token first; or the answer that refuses it."""
    if type(arrived) is not CloseArrival:
        return refused(Refusal.NOT_A_REQUEST, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_A_REQUEST, "its login token isn't a secret's value")
    who = who_asked(checker, token, expects=ActorKind.WARDEN)
    if isinstance(who, IntakeAnswer):
        return who
    if not is_text(arrived.work):
        return refused(Refusal.NOT_A_REQUEST, "its name is wrong or blank")
    if not (type(arrived.at) is datetime and has_a_zone(arrived.at)):
        return refused(Refusal.NOT_A_REQUEST, "its time is wrong or blank")
    if bytes_over(arrived.work, KEY_TEXT_BYTES):
        return refused(Refusal.CANT_BE_KEPT, f"its name is over {KEY_TEXT_BYTES} bytes")
    if not fits_a_text_column(arrived.work):
        return refused(Refusal.CANT_BE_KEPT, "its name holds a character the record can't keep")
    if holds_the_token(token, arrived.work):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    # Screened as it arrived, at the first stage; this entry is never stored.
    screened = Closed(work=arrived.work, stage=FIRST, round=1, by=who, at=arrived.at)
    refusal = refusal_of(screened, KEY_COLUMNS)
    if refusal is not None:
        return refusal
    return arrived, who


def _place(record: Record, work: str) -> Place | IntakeAnswer:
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
    return place


def _may_close(place: Place) -> IntakeAnswer | None:
    """None: the Warden may close the work."""
    why = refusal_to_close(place)
    return None if why is None else refused(Refusal.CANT_CLOSE, why.value)


def _after_adding(record: Record, entry: Closed) -> IntakeAnswer:
    """Stored only when the record now reads the work as closed by this close."""
    place = _place(record, entry.work)
    if isinstance(place, IntakeAnswer):
        return couldnt_check(f"after the close was sent to the record, {place.reason}")
    if place.closed == entry:
        return STORED
    lost = _may_close(place)
    return couldnt_check("the record doesn't read the work as closed") if lost is None else lost
