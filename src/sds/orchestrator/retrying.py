"""Who may retry a work, read from where it stands, whether it's past its limit, and, for work
waiting at Watch and report, its record (D-127, D-144, D-145, D-152, D-153, D-157 A).

The Warden may retry work that SDS raised as stuck, at a stage in `STUCK_AT`: Make raises work as
stuck when the landlord or GitHub refuses an ask Make needs for the candidate, the install fails or
times out, the launch is gone before the round's commit is written, the launch's files hold a
symlink, or the toolchain's module refuses the member's manifest, and the retry starts a new launch
(D-165); Release raises work as stuck when GitHub refuses its merge for its own reason (D-127), when
the landlord refuses the deploy (D-143), or when the default branch's head moved past the merge
before the deploy (D-147); Watch and report raises work as stuck after a failed health check when
a step of the rollback is refused, fails, or can't be checked (`sds.watch_and_report.revert`, D-158,
D-162), and the retry is allowed even once the client cancelled it, while the default branch still
has to follow the app (`Place.rolling_back`). The retry of stuck work at Watch
and report asks again from the call it's stuck on, and doesn't read the health address again. The
Warden may also retry work waiting at Make, at Verify, or at Release past its time limit
(`sds.orchestrator.waiting`, D-165 applying D-145 at Make, and D-135 and D-145 read for Verify): at
Verify the retry asks each of Verify's reads afresh, and its check runs again. It's refused while a
call there in its round has no reply yet, since the conveyor asks that again, or when nothing there
has replied in the round, since the retry names the latest reply's call. The Warden may retry work
waiting at Watch and report past its time limit only when it waits on this round's failed health
read after the release, SDS can't say whether the app was failing before the merge, and the
candidate holds no statement (`waiting.waits_for_the_wardens_retry`, D-157 A): the retry names that
read's reply, and the stage then asks for the rollback and the hold, and doesn't read the health
address again. Work that's closed, cancelled, or finished is refused, and so is work that's neither
stuck, nor waiting at Make, at Verify, or at Release, nor waiting for that retry. So is work waiting
at Watch and report for any other reason, an app that was already failing, another commit, or a read
that couldn't check, though the Warden may close it (D-152); so is work the Warden has retried there
already; and so is held work, whose way on is the lift, and which, held with nothing rolled back,
has nothing to retry (D-156 change 4). Each is refused as not stuck or waiting, in the one refusal's
words, since the model gives none of them a retry. Closed or cancelled work is refused even when a
stuck entry stands there, since the record alone takes a retry of it.

The Warden may retry work that's closed or cancelled, and that SDS stopped at Watch and report
where it stands (D-153): the retry names the stop and lifts it, and the stage runs again
(`stop_to_lift`). Once the Warden has closed the work a second time, a retry is refused as closed,
even when the first end was a cancel. Retrying any other stopped work isn't built yet, and it's
refused in those words, not refused for good, even when the work is stuck too. So is retrying a
request at Propose: SDS reads such a retry and gives it its effect
(`sds.propose.draft_station`), and it writes none until the last release reads one too (rule 29).
Every fact this reads is in `Place`, the `PastLimit` the act's caller gives, or the entries the act
read, so there's no couldn't check here. The texts a close's refusal says too are the close's
(`sds.orchestrator.closing`).
"""

from collections.abc import Sequence
from enum import Enum

from sds.orchestrator.closing import CantClose
from sds.orchestrator.entries import RETRY_NAMES, STUCK_AT, Entry, Stopped, stages_said
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, stop_on_ended_work
from sds.orchestrator.stages import Stage
from sds.orchestrator.waiting import (
    WAITS_AT,
    is_waiting_at_make,
    is_waiting_at_release,
    is_waiting_at_verify,
    waits_for_the_wardens_retry,
)

# Where the Warden retries waiting work by its latest reply, whatever the reply: Make, Verify, and
# Release.
# At Watch and report the retry takes only the failed health read (`waits_for_the_wardens_retry`).
_RETRIED_BY_ITS_REPLY = tuple(stage for stage in WAITS_AT if stage is not Stage.WATCH_AND_REPORT)


class CantRetry(Enum):
    CLOSED = CantClose.CLOSED.value
    CANCELLED = CantClose.CANCELLED.value
    STOPPED = "retrying stopped work isn't built yet"
    FINISHED = CantClose.FINISHED.value
    AT_PROPOSE = "retrying a request's draft at Propose isn't turned on yet; it can be closed"
    NOT_STUCK_OR_WAITING = (
        f"the work isn't stuck at {stages_said(STUCK_AT)}, or waiting at "
        f"{stages_said(_RETRIED_BY_ITS_REPLY)} past its time limit, or waiting at Watch and report "
        "past its time limit on a failed health check SDS couldn't say was failing before the "
        "merge, for a candidate with no statement"
    )
    A_CALL_IS_OUT = "a call is still out; the conveyor asks it again"
    NOTHING_REPLIED = "nothing has replied in this round where it waits"
    ANOTHER_ROUND = "the retry names another round than the one where the work stands"


def refusal_to_retry(
    place: Place, past: PastLimit | None, kept: Sequence[Entry]
) -> CantRetry | None:
    """None: the Warden may retry the work. `past` is whether the work is past its limit at the
    retry's time, and `kept` the entries about the work the act read."""
    if stop_to_lift(place) is not None:
        return None
    if place.closed_by_the_warden:
        return CantRetry.CLOSED
    if place.cancelled is not None and not place.rolling_back:
        return CantRetry.CANCELLED
    if place.stopped is not None:
        return CantRetry.STOPPED
    if place.finished:
        return CantRetry.FINISHED
    if place.stuck is not None or waits_for_the_wardens_retry(place, kept, past):
        return None
    if not any(
        waits(place, past)
        for waits in (is_waiting_at_make, is_waiting_at_verify, is_waiting_at_release)
    ):
        return _not_waiting(place, past)
    if place.unanswered is not None:
        return CantRetry.A_CALL_IS_OUT
    if place.replied is None:
        return CantRetry.NOTHING_REPLIED
    return None


def _not_waiting(place: Place, past: PastLimit | None) -> CantRetry:
    if place.stage is Stage.PROPOSE and past is not None:
        return CantRetry.AT_PROPOSE
    return CantRetry.NOT_STUCK_OR_WAITING


def stop_to_lift(place: Place) -> Stopped | None:
    """The stop the Warden's retry lifts, where that stage's retry names a stop: the stop on ended
    work (`stop_on_ended_work`, D-153)."""
    if Stopped not in RETRY_NAMES.get(place.stage, ()):
        return None
    return stop_on_ended_work(place)
