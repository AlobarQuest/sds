"""The Warden's retry: the Warden retries Release on work that SDS raised as stuck (HQ decisions
D-127 and D-128).

A retry arrives with the work's name, the Warden's signed login token, and when it arrived. The
token is checked first, and only a token the checker names the Warden for is taken; then the
retry's fields (rule 30), then the record is read, then whether the Warden may retry the work
(`sds.orchestrator.retrying`), and then one entry is added: a `Retried`, at the stage and round
where the work stands, naming the Warden the token checker names (rule 11) and the call name of the
stuck entry that stands there, read from the record, never from what arrived. It adds no approval,
no answer, and no directive (rule 7), and touches nothing outside the record. The steps it shares
with the client's cancel and the Warden's close are `sds.orchestrator.one_act`'s.

The read and the add are two acts, so between them the Warden can close or stop the work, and
another retry can come in. The earlier entry in the record wins, so the path reads the record again
after its add, or after the record refuses it as another retry of the same stuck entry, and answers
from it: stored when the work isn't closed, cancelled, or stopped and the stuck entry it named no
longer stands. A retry that came after a close or a stop is kept with no effect, and is refused by
name.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from dataclasses import dataclass
from datetime import datetime

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Retried
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place
from sds.orchestrator.record import Record
from sds.orchestrator.retrying import refusal_to_retry
from sds.orchestrator.stages import Stage

# The call name a retry is screened with before the record is read. It's never stored: the call
# name a retry holds is the stuck entry's.
SCREENED_CALL_NAME = "screened"


@dataclass(frozen=True)
class RetryArrival(Arrival):
    """A retry as it arrives. Nothing here is checked until the path checks it."""


def retry_the_work(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    retry refused because it lost the race to a close or a stop, add an entry."""
    return take(_RETRY, record, checker, arrived)


def _may_retry(place: Place) -> IntakeAnswer | None:
    """None: the Warden may retry the work."""
    why = refusal_to_retry(place)
    return None if why is None else refused(Refusal.CANT_RETRY, why.value)


class _Retry(Act):
    """A retry's entry names the stuck entry where the work stands, and its `ended_as`, `stuck`, is
    the field it answers rather than the one that holds it."""

    def made(self, place: Place, who: Actor, at: datetime) -> Retried:
        # `take` asks `may` first, and it refuses work that isn't stuck.
        if place.stuck is None:
            raise ValueError("only stuck work is retried")
        return Retried(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=who,
            at=at,
            call_name=place.stuck.call_name,
        )

    def screened(self, work: str, who: Actor, at: datetime) -> Retried:
        return Retried(
            work=work, stage=Stage.RELEASE, round=1, by=who, at=at, call_name=SCREENED_CALL_NAME
        )

    def unstored(self, place: Place, entry: Entry) -> str | None:
        if place.closed is not None or place.cancelled is not None:
            return "the record reads the work as ended"
        if place.stopped is not None:
            return "the record reads the work as stopped"
        if place.stuck is not None and place.stuck.name == entry.name:
            return "the record still reads the work as stuck on the call it retried"
        return None


_RETRY = _Retry(
    name="retry",
    arrival=RetryArrival,
    entry=Retried,
    by=ActorKind.WARDEN,
    may=_may_retry,
    ended_as="stuck",
    cant=Refusal.CANT_RETRY,
)
