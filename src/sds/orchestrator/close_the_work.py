"""The Warden's close: the Warden closes unfinished work that SDS stopped, or that's past its time
limit, at any stage, and inside its limit work that came to them, or that SDS raised as stuck at
Make (D-165), at Release, or at Watch and report (D-158, D-162) (HQ decisions D-109, D-127, D-128,
D-144, D-145, D-150, and D-152); closes held work too, inside Watch and
report's limit or past it: work whose change SDS rolled back and holds at Watch and report, whose
hold the Warden hasn't lifted (D-156); and closes a second time work closed or cancelled that SDS
stopped at Make or later, or that's past Watch and report's time limit (D-153).

A close arrives with the work's name, the Warden's signed login token, and when it arrived. The
token is checked first, and only a token the checker names the Warden for is taken; then the
close's fields (rule 30), then the record is read, then whether the Warden may close the work at
the close's time, against the time limits it's given (`sds.orchestrator.closing`), and then one
entry is added: a `Closed`, at the stage and round where the work stands, naming the Warden the
token checker names (rule 11). For ended work, it's the second close, which holds Watch and
report's account naming each branch left (`sds.orchestrator.stage_account`), and ends the work where
it stands. It adds no approval, no answer, and no directive (rule 7), and
touches nothing outside the record. The steps it shares with the client's cancel are
`sds.orchestrator.one_act`'s.

The read and the add are two acts, so between them the client can cancel the work, the conveyor
can stop it, and another close can come in. Of a cancel and a close, the earlier entry in the
record wins, so the path reads the record again after its add, or after the record refuses it as
another close in the same place, and answers from it. A close that came after a cancel is kept
with no effect, and is refused by name. A close after a stop counts, and lifts the stop (D-150). A
second close names the stop it ends, or, with no stop, the next one's number, and counts only when
that's still so at its place in the record (`sds.orchestrator.place.stop_a_second_close_names`): one
that lost the race to a retry that lifted its stop, or to the work's finish, is kept with no effect,
and the second close of a later stop is a new entry. A second close sent again finds it already
done.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.closing import refusal_to_close
from sds.orchestrator.entries import Closed, Entry
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place, stop_a_second_close_names
from sds.orchestrator.record import Record
from sds.orchestrator.stage_account import account_of_the_second_close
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


def _may_close(
    limits: TimeLimits, place: Place, _kept: Sequence[Entry], at: datetime
) -> IntakeAnswer | None:
    """None: the Warden may close the work at `at`. It reads where the work stands alone, so its
    entries are unused."""
    why = refusal_to_close(place, past_its_limit(limits, place, at))
    return None if why is None else refused(Refusal.CANT_CLOSE, why.value)


class _Close(Act):
    """A close of ended work is the second close, which names the stop it ends, or the next one's
    number, and which `closed_again` holds."""

    def made(self, place: Place, kept: Sequence[Entry], who: Actor, at: datetime) -> Entry:
        ends_stop = stop_a_second_close_names(place)
        if ends_stop is None:
            return super().made(place, kept, who, at)
        return Closed(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=who,
            at=at,
            account=account_of_the_second_close(place, kept),
            ends_stop=ends_stop,
        )

    def unstored(self, place: Place, entry: Entry, kept: Sequence[Entry]) -> str | None:
        if not (isinstance(entry, Closed) and entry.second):
            return super().unstored(place, entry, kept)
        if place.closed_again == entry:
            return None
        return "the record doesn't read the work as closed a second time"

    def lost(self, place: Place, entry: Entry, kept: Sequence[Entry]) -> IntakeAnswer | None:
        """By what ended the work first, whether or not it's late: late work that ended may be
        closed again, which isn't what a close that lost was sent as."""
        why = refusal_to_close(place, None)
        return None if why is None else refused(Refusal.CANT_CLOSE, why.value)


def _close(limits: TimeLimits) -> _Close:
    return _Close(
        name="close",
        arrival=CloseArrival,
        entry=Closed,
        by=ActorKind.WARDEN,
        may=partial(_may_close, limits),
        ended_as="closed",
        cant=Refusal.CANT_CLOSE,
    )
