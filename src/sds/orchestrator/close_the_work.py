"""The Warden's close: the Warden closes work that came to them, that SDS raised as stuck, that is
waiting at Release or at Watch and report past its time limit, or that SDS stopped at Make or later
(HQ decisions D-109, D-127, D-128, D-144, D-145, D-150, and D-152).

A close arrives with the work's name, the Warden's signed login token, and when it arrived. The
token is checked first, and only a token the checker names the Warden for is taken; then the
close's fields (rule 30), then the record is read, then whether the Warden may close the work at
the close's time, against the time limits it's given (`sds.orchestrator.closing`), and then one
entry is added: a `Closed`, at the stage and round where the work stands, naming the Warden the
token checker names (rule 11). It adds no approval, no answer, and no directive (rule 7), and
touches nothing outside the record. The steps it shares with the client's cancel are
`sds.orchestrator.one_act`'s.

The read and the add are two acts, so between them the client can cancel the work, the conveyor
can stop it, and another close can come in. Of a cancel and a close, the earlier entry in the
record wins, so the path reads the record again after its add, or after the record refuses it as
another close in the same place, and answers from it. A close that came after a cancel is kept
with no effect, and is refused by name. A close after a stop at Make or later counts, and lifts the
stop (D-150); one after a stop before Make has no effect.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from dataclasses import dataclass
from datetime import datetime
from functools import partial

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.closing import refusal_to_close
from sds.orchestrator.entries import Closed
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place
from sds.orchestrator.record import Record
from sds.orchestrator.waiting import past_its_limit


@dataclass(frozen=True)
class CloseArrival(Arrival):
    """A close as it arrives. Nothing here is checked until the path checks it."""


def close_the_work(
    record: Record, checker: ChecksALogin, arrived: object, *, limits: TimeLimits
) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    close refused because it lost the race to a cancel, add an entry."""
    return take(_close(limits), record, checker, arrived)


def _may_close(limits: TimeLimits, place: Place, at: datetime) -> IntakeAnswer | None:
    """None: the Warden may close the work at `at`."""
    why = refusal_to_close(place, past_its_limit(limits, place, at))
    return None if why is None else refused(Refusal.CANT_CLOSE, why.value)


def _close(limits: TimeLimits) -> Act:
    return Act(
        name="close",
        arrival=CloseArrival,
        entry=Closed,
        by=ActorKind.WARDEN,
        may=partial(_may_close, limits),
        ended_as="closed",
        cant=Refusal.CANT_CLOSE,
    )
