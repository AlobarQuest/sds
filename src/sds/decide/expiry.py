"""Work left unanswered at Decide is reminded, and expires (rule 21).

While Decide's call asks the client to answer the round's stored proposal version and nothing has
answered it, the wait counts from the work's arrival at Decide. Past the instance's reminder time,
the wait calls for one `Reminded` of the version; past Decide's time limit, for its `Expired`,
naming its fingerprint. Each is the instance's (rule 11). A version reminded once isn't reminded
again, and an entry made again is the same entry, so a step run again adds nothing.

Nothing here reads the clock: the conveyor gives the time. A round with no stored version calls
for nothing, so a record that can't be read whole never expires work: the wait goes on, and Decide's
time limit raises it, as at any stage.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sds.orchestrator.actors import Actor
from sds.orchestrator.entries import Entry, Expired, Reminded
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import Place, asks_the_client_at_decide, proposed_here
from sds.orchestrator.stages import Stage
from sds.orchestrator.waiting import past_its_limit
from sds.propose.proposal_version import fingerprint


def check_reminder(remind_after: object, limits: TimeLimits) -> timedelta:
    """The reminder time, when it's a time above zero and below Decide's time limit."""
    if not isinstance(remind_after, timedelta) or remind_after <= timedelta(0):
        raise ValueError("the reminder at Decide is a time above zero")
    if remind_after >= limits.of(Stage.DECIDE):
        raise ValueError("the reminder at Decide isn't below Decide's time limit")
    return remind_after


def expired_and_not_ended(place: Place, entries: Sequence[Entry]) -> bool:
    """Whether the round's version expired and Decide's line, the next step's, hasn't ended the work
    yet. So it's where the work stands until that step."""
    return (
        place.stage is Stage.DECIDE
        and place.line is None
        and place.ended is None
        and place.stopped is None
        and any(isinstance(entry, Expired) and entry.round == place.round for entry in entries)
    )


def what_the_wait_calls_for(
    place: Place,
    entries: Sequence[Entry],
    now: datetime,
    *,
    remind_after: timedelta | None,
    limits: TimeLimits,
    by: Actor,
) -> Reminded | Expired | None:
    """The entry the client's wait at Decide calls for at `now`: the version's `Expired` past
    Decide's time limit, and else its `Reminded` past `remind_after`. None when the work doesn't
    wait at Decide for the client's answer, no version is stored in the round, there's no reminder
    time, the wait is within it, or the version is reminded already."""
    waits = place.unanswered
    if place.stage is not Stage.DECIDE or waits is None or not asks_the_client_at_decide(waits):
        return None
    stored = proposed_here(entries, Stage.PROPOSE, place.round)
    if stored is None:
        return None
    at = {"work": place.work, "stage": Stage.DECIDE, "round": place.round, "by": by, "at": now}
    if past_its_limit(limits, place, now) is not None:
        return Expired(**at, number=stored.number, fingerprint=fingerprint(stored.version))
    since = place.limit_counts_from or place.arrived_at
    reminded = Reminded(**at, number=stored.number)
    if remind_after is None or now - since <= remind_after:
        return None
    return None if any(entry.key == reminded.key for entry in entries) else reminded
