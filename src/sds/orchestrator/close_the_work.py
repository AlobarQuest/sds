"""The Warden's close: the Warden closes work that came to them, or that SDS raised as stuck (HQ
decisions D-109, D-127, and D-128).

A close arrives with the work's name, the Warden's signed login token, and when it arrived. The
token is checked first, and only a token the checker names the Warden for is taken; then the
close's fields (rule 30), then the record is read, then whether the Warden may close the work
(`sds.orchestrator.closing`), and then one entry is added: a `Closed`, at the stage and round where
the work stands, naming the Warden the token checker names (rule 11). It adds no approval, no
answer, and no directive (rule 7), and touches nothing outside the record. The steps it shares with
the client's cancel are `sds.orchestrator.one_act`'s.

The read and the add are two acts, so between them the client can cancel the work, and another
close can come in. The earlier entry in the record wins, so the path reads the record again after
its add, or after the record refuses it as another close in the same place, and answers from it. A
close that came after a cancel is kept with no effect, and is refused by name.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from dataclasses import dataclass

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.closing import refusal_to_close
from sds.orchestrator.entries import Closed
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place
from sds.orchestrator.record import Record


@dataclass(frozen=True)
class CloseArrival(Arrival):
    """A close as it arrives. Nothing here is checked until the path checks it."""


def close_the_work(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    close refused because it lost the race to a cancel, add an entry."""
    return take(_CLOSE, record, checker, arrived)


def _may_close(place: Place) -> IntakeAnswer | None:
    """None: the Warden may close the work."""
    why = refusal_to_close(place)
    return None if why is None else refused(Refusal.CANT_CLOSE, why.value)


_CLOSE = Act(
    name="close",
    arrival=CloseArrival,
    entry=Closed,
    by=ActorKind.WARDEN,
    may=_may_close,
    ended_as="closed",
    cant=Refusal.CANT_CLOSE,
)
