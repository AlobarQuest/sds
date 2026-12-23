"""The Warden's lift of a hold: the Warden lifts the hold on work SDS held at Watch and report,
after finding out why the change broke (rule 36, HQ decisions D-128 and D-156).

A lift arrives with the work's name, the round of the hold it lifts, the Warden's signed login
token, and when it arrived. The token is checked first, and only a token the checker names the
Warden for is taken; then the lift's fields (rule 30), then the record is read, then the round,
which is a whole number from 1 or the lift isn't a whole request, then whether the Warden may lift
the hold (`refusal_to_lift`), and then one entry is added: a `Lifted`, at the stage and round of
the work's `Held` entry, naming the Warden the token checker names (rule 11). It adds no approval,
no answer, and no directive (rule 7), and touches nothing outside the record. The conveyor's next
step sends the work round again at Make, unless the work was closed or cancelled. The steps it
shares with the client's cancel and the Warden's close and retry are `sds.orchestrator.one_act`'s.

The Warden may lift only a hold that stands where the work stands, in the round the lift names, and
that no lift there names. Work with no `Held` entry where it stands is refused as not held. A lift
that names another round's hold is refused, and so is a hold already lifted, and the record adds
nothing. So a lift sent again after a lost reply does no harm, even once the work has gone round
again and a later round is held (rule 21). Work whose default branch hasn't
followed the app back yet is refused until it has (`sds.watch_and_report.catching_up`), so a new
round never starts on the failed release. Work held with nothing rolled back, whose `Held` names no
commit, has nothing to retry (D-154 addition 3, D-156 change 4): its lift is refused until the
Warden closes it or the client cancels it, so a lift never sends it round again at Make. Held work
the Warden closed or the client cancelled stays held until the Warden lifts the hold (D-156), and
is lifted as other held work is. Its lift ends the hold and never sends the work round again: the
conveyor's next step runs Watch and report as ended work (D-152).

The read and the add are two acts, so between them the Warden can close the work, another lift can
come in, and the conveyor can move the work on. The path reads the record again after its add, or
after the record refuses it as another lift of the same hold, and answers from it: stored when the
record holds a lift of the hold, whether or not the work was closed in between.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from functools import partial

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Lifted
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.watch_and_report.catching_up import catching_up


class CantLift(Enum):
    NOT_HELD = "the work isn't held where it stands"
    ANOTHER_ROUND = "the lift names another round's hold"
    LIFTED = "the hold is already lifted"
    BRANCH_BEHIND = (
        "the app was rolled back, and the default branch doesn't hold the revert yet, so a new "
        "round would start on the failed release"
    )
    NOTHING_TO_RETRY = (
        "nothing was rolled back, so there's nothing to retry: the work is closed or cancelled "
        "before its hold is lifted, and a fix is new work"
    )


@dataclass(frozen=True)
class LiftArrival(Arrival):
    """A lift as it arrives: `round` is the round of the hold it lifts. Nothing here is checked
    until the path checks it."""

    round: object


def lift_the_hold(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored adds
    an entry."""
    # Another act's arrival names no round, and `take` refuses it before it asks `may`.
    named = arrived.round if type(arrived) is LiftArrival else None
    return take(_lift(named), record, checker, arrived)


def refusal_to_lift(place: Place, round: int, kept: Sequence[Entry]) -> CantLift | None:
    """None: the Warden may lift the hold where the work stands, in `round`, read from `kept`, its
    record. Closed or cancelled work's hold is lifted wherever the default branch is, since the work
    then ends."""
    if place.held is None:
        return CantLift.NOT_HELD
    if place.held.round != round:
        return CantLift.ANOTHER_ROUND
    if place.lifted is not None:
        return CantLift.LIFTED
    if place.held.commit is None and place.ended is None:
        return CantLift.NOTHING_TO_RETRY
    if place.ended is None and catching_up(place, kept) is not None:
        return CantLift.BRANCH_BEHIND
    return None


def checked_round(named: object) -> int | IntakeAnswer:
    """The round a Warden's act names, as it arrived, when it's a whole number from 1; otherwise
    the answer that refuses it. The lift and the retry each name one (rule 30)."""
    if type(named) is not int or named < 1:
        return refused(Refusal.NOT_A_REQUEST, "its round is wrong or blank")
    return named


def _may_lift(
    named: object, place: Place, kept: Sequence[Entry], _at: datetime
) -> IntakeAnswer | None:
    """Its time isn't read: a lift has no time limit. `Act.may` is given it for the acts that do."""
    round = checked_round(named)
    if isinstance(round, IntakeAnswer):
        return round
    why = refusal_to_lift(place, round, kept)
    return None if why is None else refused(Refusal.CANT_LIFT, why.value)


class _Lift(Act):
    """A lift's entry is at its `Held` entry's stage and round, and the record holds it once the
    work has moved on, so whether it's stored is read from the record's lifts, not from `lifted`."""

    def made(self, place: Place, kept: Sequence[Entry], who: Actor, at: datetime) -> Lifted:
        # `take` asks `may` first, and it refuses work with no `Held` where it stands.
        if place.held is None:
            raise ValueError("only held work's hold is lifted")
        return Lifted(
            work=place.work, stage=place.held.stage, round=place.held.round, by=who, at=at
        )

    def screened(self, work: str, who: Actor, at: datetime) -> Lifted:
        return Lifted(work=work, stage=Stage.WATCH_AND_REPORT, round=1, by=who, at=at)

    def unstored(self, place: Place, entry: Entry, kept: Sequence[Entry]) -> str | None:
        if not any(isinstance(lift, Lifted) and lift.key == entry.key for lift in kept):
            return "the record holds no lift of the hold"
        return None


def _lift(named: object) -> _Lift:
    """The lift of the hold in the round `named`, as it arrived."""
    return _Lift(
        name="lift",
        arrival=LiftArrival,
        entry=Lifted,
        by=ActorKind.WARDEN,
        may=partial(_may_lift, named),
        ended_as="lifted",
        cant=Refusal.CANT_LIFT,
    )
