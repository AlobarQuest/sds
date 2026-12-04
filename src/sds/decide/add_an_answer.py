"""The "add an answer" path: a person at the client answers a proposal version of their work.

An answer arrives with the work's name, the proposal version's number, the fingerprint the client
saw, approve or refuse, an optional reason, the client's signed login token, and when it arrived.
The token is checked first, then the answer's fields (rule 30), then the record is read, then which
version it answers and whether its fingerprint is that version's (rule 31), then whether the client
may answer the work (`sds.decide.answering`), and then one entry is added: an `Answered`, at Decide,
in the round where the work stands, naming the person the token checker names (rules 7 and 11) and
the fingerprint computed from the stored version.

A version has one answer: the entry's key is its number, so the record refuses a second, different
one. The read and the add are two acts, so between them the conveyor can add Decide's line or stop
the work, and another answer can come in. The path reads the record again after its add, or after
the record refuses it, and answers from what the record holds: the earlier answer wins, and an
answer added after Decide's line, a stop, or a cancel is kept with no effect and refused by name.
The same answer sent again is stored, and adds nothing (rule 21).

No answer repeats the token, the reason, or the work's name as it arrived (rule 23).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from sds.decide.answering import CantAnswer, standing_of, version_to_answer
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.intake.add_a_request import REQUEST_TEXT_BYTES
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
from sds.orchestrator.actors import Actor
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Answer, Answered, ConflictError, Entry
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.table import ENTRIES

KEY_COLUMNS = key_columns(ENTRIES, "entries_by_key")
# The largest version number taken: far more than Propose writes, and short as the record's key.
LARGEST_NUMBER: Final = 2**63 - 1


@dataclass(frozen=True, kw_only=True)
class AnswerArrival:
    """An answer as it arrives. Nothing here is checked until the path checks it.

    `fingerprint` is the one the client saw. `reason` is None when the client gives none.
    """

    work: str
    number: int
    fingerprint: Fingerprint
    answer: Answer
    token: SecretValue = field(repr=False)
    at: datetime
    reason: str | None = field(default=None, repr=False)


def add_an_answer(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and
    an answer refused because it lost the race to Decide's line, a stop, or a cancel, add an entry.
    """
    checked = _checked(checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    arrival, who = checked
    read = _read(record, arrival.work)
    if isinstance(read, IntakeAnswer):
        return read
    place, entries = read
    entry = _entry(place, entries, arrival, who)
    if isinstance(entry, IntakeAnswer):
        return entry
    answer = _answer_of(entries, entry)
    if answer is not None:
        return answer
    try:
        record.add(entry)
    except ConflictError:
        # Not swallowed: another answer took this version first, and the record says which.
        return _after_adding(record, entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_ANSWER)
    return _after_adding(record, entry)


def _checked(checker: ChecksALogin, arrived: object) -> tuple[AnswerArrival, Actor] | IntakeAnswer:
    """The answer and who gave it, checked token first; or the answer that refuses it."""
    if type(arrived) is not AnswerArrival:
        return refused(Refusal.NOT_AN_ANSWER, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_AN_ANSWER, "its login token isn't a secret's value")
    who = who_asked(checker, token)
    if isinstance(who, IntakeAnswer):
        return who
    over = _over_a_cap(arrived)
    if over is not None:
        return over
    if wrong := _not_whole(arrived):
        return refused(Refusal.NOT_AN_ANSWER, wrong)
    refusal = _texts_refusal(arrived, token)
    if refusal is None:
        refusal = refusal_of(_screened(arrived, who), KEY_COLUMNS)
    return (arrived, who) if refusal is None else refusal


def _texts_refusal(arrived: AnswerArrival, token: SecretValue) -> IntakeAnswer | None:
    """The name's and the reason's: a character the record can't keep, or the login token."""
    texts = {"name": arrived.work}
    if arrived.reason is not None:
        texts["reason"] = arrived.reason
    for what, value in texts.items():
        if not fits_a_text_column(value):
            return refused(Refusal.CANT_BE_KEPT, f"its {what} holds a character the record can't")
    if holds_the_token(token, *texts.values()):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    return None


def _over_a_cap(arrived: AnswerArrival) -> IntakeAnswer | None:
    """Checked before anything else reads the name or the reason whole. The reason is held to a
    request's cap."""
    for what, value, cap in (
        ("name", arrived.work, KEY_TEXT_BYTES),
        ("reason", arrived.reason, REQUEST_TEXT_BYTES),
    ):
        if type(value) is str and bytes_over(value, cap):
            return refused(Refusal.CANT_BE_KEPT, f"its {what} is over {cap} bytes")
    return None


def _not_whole(arrived: AnswerArrival) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    number = arrived.number
    fields = (
        ("its name", is_text(arrived.work)),
        ("its number", type(number) is int and 1 <= number <= LARGEST_NUMBER),
        ("its fingerprint", type(arrived.fingerprint) is Fingerprint),
        ("its answer", type(arrived.answer) is Answer),
        ("its reason", arrived.reason is None or is_text(arrived.reason)),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )
    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")


def _screened(arrived: AnswerArrival, who: Actor) -> Answered:
    """The answer as it arrived, at the first round, to screen; this entry is never stored."""
    return Answered(
        work=arrived.work,
        stage=Stage.DECIDE,
        round=1,
        by=who,
        at=arrived.at,
        number=arrived.number,
        fingerprint=arrived.fingerprint,
        answer=arrived.answer,
        reason=arrived.reason,
    )


def _read(record: Record, work: str) -> tuple[Place, tuple[Entry, ...]] | IntakeAnswer:
    try:
        entries = tuple(record.entries(work))
        place = where_it_stands(work, entries)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat the work's name.
        return couldnt_check(f"the record couldn't be read: {type(error).__name__}")
    if not entries:
        return refused(Refusal.NO_SUCH_WORK)
    if place is None:
        return couldnt_check("the work hasn't entered the flow, so its door can't be read yet")
    return place, entries


def _entry(
    place: Place, entries: tuple[Entry, ...], arrival: AnswerArrival, who: Actor
) -> Answered | IntakeAnswer:
    """The answer's entry, with the fingerprint computed from the stored version it answers."""
    version = version_to_answer(place, entries, arrival.number)
    if isinstance(version, CouldntRead):
        return couldnt_check(version.reason)
    if isinstance(version, CantAnswer):
        return refused(Refusal.CANT_ANSWER, version.value)
    computed = fingerprint(version.version)
    if computed != arrival.fingerprint:
        return refused(Refusal.NOT_THE_VERSION)
    return Answered(
        work=place.work,
        stage=Stage.DECIDE,
        round=version.round,
        by=who,
        at=arrival.at,
        number=arrival.number,
        fingerprint=computed,
        answer=arrival.answer,
        reason=arrival.reason,
    )


def _answer_of(entries: tuple[Entry, ...], entry: Answered) -> IntakeAnswer | None:
    """What the record holds makes of the answer. None: nothing is kept under its key yet, and the
    work may be answered."""
    standing = standing_of(entries, entry)
    if standing is None:
        return None
    if isinstance(standing, CantAnswer):
        return refused(Refusal.CANT_ANSWER, standing.value)
    return STORED if standing == entry else refused(Refusal.ANOTHER_ANSWER)


def _after_adding(record: Record, entry: Answered) -> IntakeAnswer:
    """Stored only when the record holds this answer, with the work at Decide before it."""
    read = _read(record, entry.work)
    if isinstance(read, IntakeAnswer):
        return couldnt_check(f"after the answer was sent to the record, {read.reason}")
    _, entries = read
    answer = _answer_of(entries, entry)
    if answer is None or not any(kept.key == entry.key for kept in entries):
        return couldnt_check("the record doesn't hold the answer it was sent")
    return answer
