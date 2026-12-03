"""The "cancel my work" path: a person at the client cancels their own work (HQ decision D-109).

A cancel arrives with the work's name, the client's signed login token, and when it arrived. The
token is checked first, then the cancel's fields (rule 30), then the record is read, then whether
the client may cancel the work (`sds.orchestrator.cancelling`), and then one entry is added: a
`Cancelled`, at the stage and round where the work stands, naming the person the token checker
names (rule 11). It touches nothing outside the record.

The read and the add are two acts, so the conveyor can move the work to Release, or stop it, between
them, and another cancel can come in. The earlier entry in the record wins, so the path reads the
record again after its add, or after the record refuses it as another cancel in the same place, and
answers from it: a cancel that came after the move or the stop is kept, has no effect, and is
refused.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from dataclasses import dataclass, field
from datetime import datetime

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    ChecksALogin,
    fits_a_text_column,
    has_a_zone,
    holds_the_token,
    is_text,
    key_columns,
    refusal_of,
    refusal_of_adding,
    who_asked,
)
from sds.orchestrator.actors import Actor
from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.entries import Cancelled, ConflictError
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import FIRST
from sds.record.table import ENTRIES

KEY_COLUMNS = key_columns(ENTRIES, "entries_by_key")


@dataclass(frozen=True)
class CancelArrival:
    """A cancel as it arrives. Nothing here is checked until the path checks it."""

    work: str
    token: SecretValue = field(repr=False)
    at: datetime


def cancel_my_work(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    cancel refused because it lost the race to Release, add an entry."""
    checked = _checked(checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    cancel, who = checked
    place = _place(record, cancel.work)
    if isinstance(place, IntakeAnswer):
        return place
    answer = _may_cancel(place)
    if answer is not None:
        return answer
    entry = Cancelled(work=place.work, stage=place.stage, round=place.round, by=who, at=cancel.at)
    try:
        record.add(entry)
    except ConflictError:
        # Not swallowed: another cancel took this place first, and the record says which.
        return _after_adding(record, entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.CANT_CANCEL)
    return _after_adding(record, entry)


def _checked(checker: ChecksALogin, arrived: object) -> tuple[CancelArrival, Actor] | IntakeAnswer:
    """The cancel and who made it, checked token first; or the answer that refuses it."""
    if type(arrived) is not CancelArrival:
        return refused(Refusal.NOT_A_REQUEST, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_A_REQUEST, "its login token isn't a secret's value")
    who = who_asked(checker, token)
    if isinstance(who, IntakeAnswer):
        return who
    if not is_text(arrived.work):
        return refused(Refusal.NOT_A_REQUEST, "its name is wrong or blank")
    if not (type(arrived.at) is datetime and has_a_zone(arrived.at)):
        return refused(Refusal.NOT_A_REQUEST, "its time is wrong or blank")
    if _over(arrived.work, KEY_TEXT_BYTES):
        return refused(Refusal.CANT_BE_KEPT, f"its name is over {KEY_TEXT_BYTES} bytes")
    if not fits_a_text_column(arrived.work):
        return refused(Refusal.CANT_BE_KEPT, "its name holds a character the record can't keep")
    if holds_the_token(token, arrived.work):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    # Screened as it arrived, at the first stage; this entry is never stored.
    screened = Cancelled(work=arrived.work, stage=FIRST, round=1, by=who, at=arrived.at)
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
        return couldnt_check("the work hasn't entered the flow, so its door can't be read yet")
    return place


def _may_cancel(place: Place) -> IntakeAnswer | None:
    """None: the client may cancel the work."""
    why = refusal_to_cancel(place)
    if why is None:
        return None
    if isinstance(why, CantCancel):
        return refused(Refusal.CANT_CANCEL, why.value)
    return couldnt_check(why.reason)


def _after_adding(record: Record, entry: Cancelled) -> IntakeAnswer:
    """Stored only when the record now reads the work as cancelled by this cancel."""
    place = _place(record, entry.work)
    if isinstance(place, IntakeAnswer):
        return couldnt_check(f"after the cancel was sent to the record, {place.reason}")
    if place.cancelled == entry:
        return STORED
    lost = _may_cancel(place)
    return couldnt_check("the record doesn't read the work as cancelled") if lost is None else lost


def _over(text: str, cap: int) -> bool:
    """A character is at least a byte, so a longer text is over without being encoded. Half a pair
    counts as its own bytes."""
    return len(text) > cap or len(text.encode(errors="surrogatepass")) > cap
