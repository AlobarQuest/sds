"""The client's mark that an exposed credential SDS can't rotate is rotated (rule 24; rules 11, 28,
30, and 31). It arrives on `POST /answers` (`sds.instance.web.client_paths`), told from the other
answers by its `exposure`, the notice's name.

A mark arrives with the notice's name, the answer `rotated`, the client's signed login token, and
when it arrived. The token is checked first, as for any answer (D-106), then the mark's fields (rule
30), then the notice is read from the record. Then one entry is added: a `MarkedRotated`, naming the
person the token checker names (rule 11). SDS doesn't check the new value, which the client's vendor
holds: the record says the client marked it. After it, the exposure lane raises the notice no more.

A notice has one mark: the same person's mark sent again is stored, and adds nothing (rule 21);
another person's, once one is kept, is refused. No answer repeats the token or the notice's name as
it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.wire import ROTATED
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    WORK_KEYS,
    ChecksALogin,
    has_a_zone,
    over_a_cap,
    refusal_of,
    refusal_of_adding,
    who_asked,
    wrong_or_blank,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.exposures import MarkedRotated, exposure_of, is_an_exposure
from sds.orchestrator.stages import Stage


class Marks(Protocol):
    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


@dataclass(frozen=True, kw_only=True)
class MarkArrival:
    """A mark as it arrives. Nothing here is checked until the path checks it."""

    exposure: str
    answer: str
    token: SecretValue = field(repr=False)
    at: datetime


def add_a_mark(record: Marks, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored adds
    an entry."""
    checked = _checked(checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    mark = checked
    kept = _kept(record, mark)
    if kept is not None:
        return kept
    try:
        record.add(mark)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_MARK)
    return STORED


def _checked(checker: ChecksALogin, arrived: object) -> MarkedRotated | IntakeAnswer:
    """The mark's entry, checked token first; or the answer that refuses it."""
    if type(arrived) is not MarkArrival:
        return refused(Refusal.NOT_AN_ANSWER, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_AN_ANSWER, "its login token isn't a secret's value")
    who = who_asked(checker, token, expects=ActorKind.PERSON_AT_THE_CLIENT)
    if isinstance(who, IntakeAnswer):
        return who
    over = over_a_cap(("exposure", arrived.exposure, KEY_TEXT_BYTES))
    if over is not None:
        return over
    wrong = wrong_or_blank(
        ("its exposure", is_an_exposure(arrived.exposure)),
        ("its answer", arrived.answer == ROTATED),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )
    if wrong:
        return refused(Refusal.NOT_AN_ANSWER, wrong)
    return _entry(arrived, who)


def _entry(arrived: MarkArrival, who: Actor) -> MarkedRotated | IntakeAnswer:
    entry = MarkedRotated(work=arrived.exposure, stage=Stage.INTAKE, round=1, by=who, at=arrived.at)
    refusal = refusal_of(entry, WORK_KEYS)
    return entry if refusal is None else refusal


def _kept(record: Marks, mark: MarkedRotated) -> IntakeAnswer | None:
    """What the record already holds makes of the mark. None: the notice is there, unmarked."""
    try:
        exposure = exposure_of(mark.work, tuple(record.entries(mark.work)))
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text, which
        # can repeat the notice's name or a row.
        return couldnt_check(f"the notice couldn't be read: {type(error).__name__}")
    if exposure is None:
        return refused(Refusal.NO_EXPOSURE)
    if exposure.marked is None:
        return None
    return STORED if exposure.marked == mark else refused(Refusal.ANOTHER_MARK)
