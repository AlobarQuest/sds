"""Whether work is waiting at a stage in `WAITS_AT`, Make, Verify, Release, or Watch and report,
which the Warden's retry reads: Make's, Verify's, and Release's, and Watch and report's on a failed
health read alone (HQ decisions D-144, D-145, D-152, D-157 A, and D-165). The Warden's close reads
only whether work is past its limit (`past_its_limit`), at any stage (`sds.orchestrator.closing`).

Work waits at Make when an ask there couldn't check after rule 21's tries (D-165, which applies
D-145 at Make). Work waits at Verify when a check there couldn't check after rule 21's tries, so
Verify gave no line (D-135 and D-145, read for Verify). Work at Verify with its line waits for the
client's acceptance, which no retry gives, so it isn't waiting here. Work waits at Release when the
app hasn't reported the merged commit by Release's time limit, or a Release call couldn't check
after rule 21's tries. It waits at Watch and report when the app reported another commit, or the
read couldn't check after the tries (D-149), or when the app failed its health check after the
release and no rollback is asked (D-154, D-157 A). Either way, it's raised to the Warden as an alert
past its limit. Here it's read from where the work stands and whether it's past its limit: work at a
stage in `WAITS_AT` past that stage's limit that isn't stuck, finished, closed, cancelled, or
stopped, and at Verify has no line. Whether work waiting at Watch and report waits for the Warden's
retry is read from its record too, by `health_after.health_failed`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from sds.orchestrator.entries import Entry
from sds.orchestrator.limits import PastLimit, TimeLimits
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import health_failed, names_the_health_read

WAITS_AT = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE, Stage.WATCH_AND_REPORT)


def past_its_limit(limits: TimeLimits, place: Place, at: datetime) -> PastLimit | None:
    """`limits.past` at the act's time. A time before the work's arrival is read as not past, so an
    act refuses the work as not waiting rather than raise."""
    if at < place.arrived_at:
        return None
    return limits.past(place, at)


@dataclass(frozen=True)
class LimitsAt:
    """The stages' time limits, read at one time, `at`."""

    limits: TimeLimits
    at: datetime

    def past(self, place: Place) -> PastLimit | None:
        return past_its_limit(self.limits, place, self.at)

    def arrived_before(self) -> Mapping[Stage, datetime]:
        """For each stage, the time that all work past its limit there arrived before. Work the
        Warden retried there may have arrived before it and be within its limit."""
        return {stage: self.at - self.limits.of(stage) for stage in Stage}


def is_waiting(place: Place, past: PastLimit | None) -> bool:
    """Waiting at a stage in `WAITS_AT`."""
    return (
        past is not None
        and place.stage in WAITS_AT
        and place.stuck is None
        and not place.finished
        and place.closed is None
        and place.cancelled is None
        and place.stopped is None
        and not (place.stage is Stage.VERIFY and place.line is not None)
    )


def is_waiting_at_make(place: Place, past: PastLimit | None) -> bool:
    """Waiting at Make: the Warden may retry it, since a retry is a Make entry (D-165)."""
    return place.stage is Stage.MAKE and is_waiting(place, past)


def is_waiting_at_verify(place: Place, past: PastLimit | None) -> bool:
    """Waiting at Verify: the Warden may retry it, since a retry is a Verify entry, and Verify asks
    each read afresh after it."""
    return place.stage is Stage.VERIFY and is_waiting(place, past)


def is_waiting_at_release(place: Place, past: PastLimit | None) -> bool:
    """Waiting at Release: the Warden may retry it, since a retry is a Release entry."""
    return place.stage is Stage.RELEASE and is_waiting(place, past)


def is_waiting_at_watch_and_report(place: Place, past: PastLimit | None) -> bool:
    """Waiting at Watch and report, for any reason."""
    return place.stage is Stage.WATCH_AND_REPORT and is_waiting(place, past)


def waits_for_the_wardens_retry(
    place: Place, kept: Sequence[Entry], past: PastLimit | None
) -> bool:
    """Waiting at Watch and report on this round's failed health read after the release, when SDS
    can't say whether the app was failing before the merge, the candidate holds no statement, and
    the Warden hasn't retried it yet (D-157 A), read from `kept`, the work's record: the Warden may
    retry it, and the retry asks for the rollback and the hold. The latest reply where the work
    stands must be that read's, since the retry names it."""
    if not is_waiting_at_watch_and_report(place, past):
        return False
    if place.replied is None or not names_the_health_read(place.replied.call_name):
        return False
    given = Given(work=place.work, stage=place.stage, round=place.round, entries=tuple(kept))
    failed = health_failed(given)
    return failed is not None and failed.waits_for_the_retry
