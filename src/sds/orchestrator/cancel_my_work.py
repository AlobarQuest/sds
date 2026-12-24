"""The "cancel my work" path: a person at the client cancels their own work (HQ decision D-109).

A cancel arrives with the work's name, the client's signed login token, and when it arrived. The
token is checked first, then the cancel's fields (rule 30), then the record is read, then whether
the client may cancel the work (`sds.orchestrator.cancelling`), and then one entry is added: a
`Cancelled`, at the stage and round where the work stands, naming the person the token checker
names (rule 11). It touches nothing outside the record. The steps it shares with the Warden's close
are `sds.orchestrator.one_act`'s.

The client may cancel held work from the hold, at Watch and report (D-156). The read and the add are
two acts, so between them the conveyor can move the work to Release or add Decide's line naming an
approval that isn't the client's, the Warden can close the work or lift the hold, and another cancel
can come in. The earlier entry in the record wins, so the path reads the record again after its add,
or after the record refuses it as another cancel in the same place, and answers from it. A cancel
that came after any of them is kept with no effect, and is refused by name, or is couldn't check
when the approval can't be read. One that came after a stop counts, and is stored. A cancel from the
hold that the Warden's lift came before isn't kept: the record refuses it, and the answer is
couldn't check, naming the record's refusal; sent again once the work stands at Make of the next
round, it's taken.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sds.intake.answers import IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.entries import Cancelled, Entry
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place
from sds.orchestrator.record import Record


@dataclass(frozen=True)
class CancelArrival(Arrival):
    """A cancel as it arrives. Nothing here is checked until the path checks it."""


def cancel_my_work(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    cancel refused because it lost the race to Release, add an entry."""
    return take(_CANCEL, record, checker, arrived)


def _may_cancel(place: Place, _kept: Sequence[Entry], _at: datetime) -> IntakeAnswer | None:
    """None: the client may cancel the work. The cancel reads no time limit, and nothing but where
    the work stands, so its time and its entries are unused."""
    why = refusal_to_cancel(place)
    if why is None:
        return None
    if isinstance(why, CantCancel):
        return refused(Refusal.CANT_CANCEL, why.value)
    return couldnt_check(why.reason)


_CANCEL = Act(
    name="cancel",
    arrival=CancelArrival,
    entry=Cancelled,
    by=ActorKind.PERSON_AT_THE_CLIENT,
    may=_may_cancel,
    ended_as="cancelled",
    cant=Refusal.CANT_CANCEL,
)
