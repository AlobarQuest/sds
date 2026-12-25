"""The Warden's retry: the Warden retries Propose on a request past its time limit whose drafts used
every try, Make on work that SDS raised as stuck there (D-165), Verify on work waiting there past
its time limit (D-135 and D-145, read for Verify), Release on work that SDS raised as stuck there,
or on work waiting at Release past its time limit (HQ decisions D-127, D-128, D-144, and D-145), and
Watch and report on work SDS raised as stuck there after a failed health check, because a step of
the rollback was refused, failed, or couldn't be checked (D-158, D-162), or on work waiting there
past its time limit on a failed health check after the release that SDS couldn't say was failing
before the merge, for a candidate with no statement (D-157 A). The Warden also retries work closed
or cancelled that SDS stopped at Make or later, which lifts the stop (D-153).

A retry arrives with the work's name, the round where the Warden saw the work stuck, waiting, or
stopped, the Warden's signed login token, and when it arrived. The token is checked first, and only
a token the checker names the Warden for is taken; then the retry's fields (rule 30), then the
record is read, then the round, which is a whole number from 1 or the retry isn't a whole request,
and which must be the round where the work stands, then whether the Warden may retry the work at the
retry's time, against the time limits it's given (`sds.orchestrator.retrying`), and then one entry
is added: a `Retried`, at the stage and round where the work stands, naming the Warden the token
checker names (rule 11) and a name read from the record, never from what arrived. For stuck work
it's the call name of the stuck entry that stands there; for a request at Propose, the number of the
round's last try of a draft; for other waiting work, that of the latest reply at the stage in the
round, at Verify or at Release, or at Watch and report the failed health read's, which restarts
Watch and report's time limit (D-146) and after which the stage asks for the rollback and the hold;
for a stop on ended work, the stop's name. It adds no approval, no answer, and no directive (rule
7), and touches nothing outside the record. The steps it shares with the client's cancel and the
Warden's close are `sds.orchestrator.one_act`'s.

The read and the add are two acts, so between them the Warden can close or stop the work, and
another retry can come in. The earlier entry in the record wins, so the path reads the record again
after its add, or after the record refuses it as another retry of the same call, and answers from
it: stored when the work isn't closed, cancelled, or stopped, apart from cancelled work whose
default branch still has to follow the app (`Place.rolling_back`), no stuck entry of the call it
named stands, and the record holds a retry of that call at the stage and round where the work
stands. A retry of a stop is stored, as already done, when the record reads a retry of that stop as
lifting it, even when the work has stopped again since (`sds.orchestrator.place.lifting_retries`). A
retry that came after a close, a stop, or the Warden's second close (D-153) is kept with no effect,
and is refused by name. A retry of waiting work sent again within the limit the first one restarted
is refused as not stuck or waiting, and the record adds nothing (rule 21); at Watch and report, so
is one sent again past it, since the health read is retried once. A retry sent again once the work
has gone round again names the round it was sent for, so it's refused as naming another round, and
never retries the later round's call or stop (rule 21). Every retry names its round, at Propose, at
Make, at Release, and at Watch and report, so there's one rule for the field.

No answer repeats the token or the work's name as it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Retried
from sds.orchestrator.lift_the_hold import checked_round
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.one_act import Act, Arrival, take
from sds.orchestrator.place import Place, lifting_retries, retried_here
from sds.orchestrator.record import Record
from sds.orchestrator.retrying import CantRetry, refusal_to_retry, stop_to_lift
from sds.orchestrator.stages import Stage
from sds.orchestrator.waiting import past_its_limit
from sds.propose.tries_used import tries_of

# The call name a retry is screened with before the record is read. It's never stored: the call
# name a retry holds is read from the record.
SCREENED_CALL_NAME = "screened"


@dataclass(frozen=True)
class RetryArrival(Arrival):
    """A retry as it arrives: `round` is the round where the Warden retries the work. Nothing here
    is checked until the path checks it."""

    round: object


def retry_the_work(
    record: Record,
    checker: ChecksALogin,
    arrived: object,
    *,
    limits: TimeLimits,
    draft_tries: int,
) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored, and a
    retry refused because it lost the race to a close or a stop, add an entry. `limits` are the
    stages' time limits, and `draft_tries` how many tries a draft at Propose gets."""
    # Another act's arrival names no round, and `take` refuses it before it asks `may`.
    named = arrived.round if type(arrived) is RetryArrival else None
    return take(_retry(limits, draft_tries, named), record, checker, arrived)


def _may_retry(
    limits: TimeLimits,
    draft_tries: int,
    named: object,
    place: Place,
    kept: Sequence[Entry],
    at: datetime,
) -> IntakeAnswer | None:
    """None: the Warden may retry the work at `at`, in the round `named`, as it arrived, read from
    where it stands and `kept`, the entries about it the act read."""
    round = checked_round(named)
    if isinstance(round, IntakeAnswer):
        return round
    if round != place.round:
        return refused(Refusal.CANT_RETRY, CantRetry.ANOTHER_ROUND.value)
    why = refusal_to_retry(place, past_its_limit(limits, place, at), kept, draft_tries)
    return None if why is None else refused(Refusal.CANT_RETRY, why.value)


class _Retry(Act):
    """A retry's entry names a call, or a stop, read from where the work stands, and its `ended_as`,
    `stuck`, is the field it answers for stuck work rather than the one that holds it."""

    def made(self, place: Place, kept: Sequence[Entry], who: Actor, at: datetime) -> Retried:
        # `take` asks `may` first, and it refuses work neither stuck, nor waiting with a reply, nor
        # at Propose with every try used, nor with a stop to lift. A stop is lifted only on ended
        # work, so the text below is for the others. Work waiting at Watch and report for the
        # Warden's retry has a reply where it stands: its failed health read's.
        stop = stop_to_lift(place)
        if stop is not None:
            call_name = stop.name
        elif place.stuck is not None:
            call_name = place.stuck.call_name
        elif place.stage is Stage.PROPOSE:
            call_name = tries_of(kept, place.round)[-1].name
        elif place.replied is not None:
            call_name = place.replied.call_name
        else:
            raise ValueError("only stuck work, or work with a reply where it stands, is retried")
        return Retried(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=who,
            at=at,
            call_name=call_name,
        )

    def screened(self, work: str, who: Actor, at: datetime) -> Retried:
        return Retried(
            work=work, stage=Stage.RELEASE, round=1, by=who, at=at, call_name=SCREENED_CALL_NAME
        )

    def unstored(self, place: Place, entry: Entry, kept: Sequence[Entry]) -> str | None:
        if isinstance(entry, Retried) and entry.names_a_stop:
            if any(retry.key == entry.key for retry in lifting_retries(kept)):
                return None
            return "the record doesn't read the retry as lifting the stop it named"
        if place.ended is not None and not place.rolling_back:
            return "the record reads the work as ended"
        if place.stopped is not None:
            return "the record reads the work as stopped"
        if place.stuck is not None and place.stuck.name == entry.name:
            return "the record still reads the work as stuck on the call it retried"
        retries = retried_here(kept, entry.stage, entry.round)
        if not any(retry.name == entry.name for retry in retries):
            return "the record holds no retry of the call it named"
        return None


def _retry(limits: TimeLimits, draft_tries: int, named: object) -> _Retry:
    """The retry in the round `named`, as it arrived."""
    return _Retry(
        name="retry",
        arrival=RetryArrival,
        entry=Retried,
        by=ActorKind.WARDEN,
        may=partial(_may_retry, limits, draft_tries, named),
        ended_as="stuck",
        cant=Refusal.CANT_RETRY,
    )
