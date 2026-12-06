"""The add-an-acceptance path: a person at the client accepts, or doesn't accept, the result of a
round of work they asked for (D-132; rule 10).

An acceptance arrives with the work's name, the round, accept or not accept, a reason when they
don't accept, the client's signed login token, and when it arrived. The round names the candidate:
a round holds one. The token is checked first, then the fields (rule 30), then the record is read,
then whether the client may answer the round (`sds.orchestrator.accepting`), and then one entry is
added: an `Accepted` or a `NotAccepted`, at Release, in that round, naming the person the token
checker names (rules 7, 11, and 31). A reason given with accept is refused, never dropped.

A round has one answer that stands: the first that comes once Verify has its line
(`sds.orchestrator.place.clients_answer`). When the round already holds one, the path judges the
round on the entries before it, and the same answer, in kind and reason, is stored and adds nothing
(rule 21), whether or not the conveyor has stepped since; any other is refused. The read and the add
are two acts, so the path reads the record again after its add, or after the record refuses it, and
answers from what the record holds: an answer that lost the race is kept with no effect and refused
by name (rule 28).

No answer repeats the token, the reason, or the work's name as it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from sds.decide.add_an_answer import KEY_COLUMNS, LARGEST_NUMBER
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.wire import ACCEPT, NOT_ACCEPT
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    REQUEST_TEXT_BYTES,
    ChecksALogin,
    a_character_it_cant_keep,
    has_a_zone,
    holds_the_token,
    is_text,
    over_a_cap,
    refusal_of,
    refusal_of_adding,
    who_asked,
    wrong_or_blank,
)
from sds.orchestrator.accepting import CantAccept, refusal_to_accept
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Accepted, ConflictError, Entry, NotAccepted
from sds.orchestrator.place import clients_answer, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage

type ClientsAnswer = Accepted | NotAccepted


class Acceptance(Enum):
    """The client's answer to a round's result."""

    ACCEPT = ACCEPT
    NOT_ACCEPT = NOT_ACCEPT


@dataclass(frozen=True, kw_only=True)
class AcceptanceArrival:
    """An acceptance as it arrives. Nothing here is checked until the path checks it.

    `reason` is None when the client gives none.
    """

    work: str
    round: int
    answer: Acceptance
    token: SecretValue = field(repr=False)
    at: datetime
    reason: str | None = field(default=None, repr=False)


def add_an_acceptance(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and
    an answer refused because it lost a race, add an entry."""
    entry = _checked(checker, arrived)
    if isinstance(entry, IntakeAnswer):
        return entry
    read = _read(record, entry.work)
    if isinstance(read, IntakeAnswer):
        return read
    answer = _answer_of(read, entry)
    if answer is not None:
        return answer
    try:
        record.add(entry)
    except ConflictError:
        # Not swallowed: another answer took the round first, and the record says which.
        return _after_adding(record, entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.CANT_ACCEPT)
    return _after_adding(record, entry)


def _checked(checker: ChecksALogin, arrived: object) -> ClientsAnswer | IntakeAnswer:
    """The entry the acceptance makes, checked token first; or the answer that refuses it."""
    if type(arrived) is not AcceptanceArrival:
        return refused(Refusal.NOT_AN_ANSWER, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_AN_ANSWER, "its login token isn't a secret's value")
    who = who_asked(checker, token, expects=ActorKind.PERSON_AT_THE_CLIENT)
    if isinstance(who, IntakeAnswer):
        return who
    over = over_a_cap(
        ("name", arrived.work, KEY_TEXT_BYTES), ("reason", arrived.reason, REQUEST_TEXT_BYTES)
    )
    if over is not None:
        return over
    if wrong := _not_whole(arrived):
        return refused(Refusal.NOT_AN_ANSWER, wrong)
    refusal = _texts_refusal(arrived, token)
    if refusal is not None:
        return refusal
    entry = _entry(arrived, who)
    refusal = refusal_of(entry, KEY_COLUMNS)
    return entry if refusal is None else refusal


def _not_whole(arrived: AcceptanceArrival) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    round, answer, reason = arrived.round, arrived.answer, arrived.reason
    return wrong_or_blank(
        ("its name", is_text(arrived.work)),
        ("its round", type(round) is int and 1 <= round <= LARGEST_NUMBER),
        ("its answer", type(answer) is Acceptance),
        ("its reason", reason is None or (is_text(reason) and answer is Acceptance.NOT_ACCEPT)),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )


def _texts_refusal(arrived: AcceptanceArrival, token: SecretValue) -> IntakeAnswer | None:
    """The name's and the reason's: a character the record can't keep, or the login token."""
    texts = {"name": arrived.work}
    if arrived.reason is not None:
        texts["reason"] = arrived.reason
    kept = a_character_it_cant_keep(*texts.items())
    if kept is not None:
        return kept
    if holds_the_token(token, *texts.values()):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    return None


def _entry(arrived: AcceptanceArrival, who: Actor) -> ClientsAnswer:
    """The entry, screened before the record is read, and added as it is."""
    at = {"work": arrived.work, "stage": Stage.RELEASE, "round": arrived.round}
    if arrived.answer is Acceptance.ACCEPT:
        return Accepted(**at, by=who, at=arrived.at)
    return NotAccepted(**at, by=who, at=arrived.at, reason=arrived.reason)


def _read(record: Record, work: str) -> tuple[Entry, ...] | IntakeAnswer:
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
    return entries


def _answer_of(entries: Sequence[Entry], entry: ClientsAnswer) -> IntakeAnswer | None:
    """What the record holds makes of the acceptance. None: no answer stands for its round, and the
    client may answer it.

    When an answer stands, the round is judged on the entries before it, so the same answer sent
    again once the conveyor has stepped is still stored.
    """
    standing = clients_answer(entries, entry.round)
    before = entries if standing is None else entries[: _position(entries, standing)]
    place = where_it_stands(entry.work, before)
    why = CantAccept.NOT_WAITING if place is None else refusal_to_accept(place, entry.round)
    if isinstance(why, CouldntRead):
        return couldnt_check(why.reason)
    if why is not None:
        return refused(Refusal.CANT_ACCEPT, why.value)
    if standing is None:
        return None
    if _said(standing) == _said(entry):
        return STORED
    return refused(Refusal.CANT_ACCEPT, CantAccept.ANSWERED.value)


def _position(entries: Sequence[Entry], kept: Entry) -> int:
    """Where `kept`, one of `entries` itself, is among them. Entries that differ only in `at` are
    equal, so it's found by identity."""
    return next(number for number, entry in enumerate(entries) if entry is kept)


def _said(answer: ClientsAnswer) -> tuple[type, str | None]:
    """What an answer is, for a resend: its kind and its reason. Not who gave it, nor when."""
    return type(answer), answer.reason if isinstance(answer, NotAccepted) else None


def _after_adding(record: Record, entry: ClientsAnswer) -> IntakeAnswer:
    """Stored only when the answer that stands for the round is this one's kind and reason. A
    record that no longer holds the work gives couldn't check in fixed words."""
    read = _read(record, entry.work)
    if isinstance(read, IntakeAnswer) and read.refusal is Refusal.NO_SUCH_WORK:
        return couldnt_check(
            "after the acceptance was sent to the record, the record held no entry for the work"
        )
    if isinstance(read, IntakeAnswer):
        return couldnt_check(f"after the acceptance was sent to the record, {read.reason}")
    answer = _answer_of(read, entry)
    if answer is None or not any(kept.key == entry.key for kept in read):
        return couldnt_check("the record doesn't hold the acceptance it was sent")
    return answer
