"""What's known of the runner, for the health answer and the heartbeat: whether its passes finish in
time, whether each lane's last run did, what the Warden's stop last answered, and whether its alerts
arrive (rule 21).

The runner writes here as it goes, and `look` reads what it last wrote. Neither waits for the other,
so a hung pass is seen from outside it. Times are the process's own clock's, never the wall clock's.

- **The runner.** It's late once a pass's time limit, and the wait before a pass, have both gone by
  since its last pass finished, or since it could begin its first. Before its first pass finishes,
  it couldn't check. A pass that raised didn't finish. A runner that waits for the record's lock
  runs no pass, and says so: it's late only when it stops asking for the lock.
- **Each lane.** `TimedLane` stands around it, off the loop, so a run that hangs there is seen too.
  A lane is late when a run takes longer than its time limit, the lanes' or one of its own, and
  failed when its last run raised. It's late too once its runs have waited that long for a
  connection to the record, with none finishing. One the Warden's stop holds stays late or failed
  when it was, since the stop mends neither, and is held otherwise.
- **The Warden's stop.** Clear and stopped are both fine: a stop set on purpose isn't a failure. One
  that can't be read couldn't check.
- **The alerts.** The book of the runner's alerts says whether they arrive
  (`sds.instance.alert_book`). While the runner waits for the lock it has a book of its own, so a
  failure in either counts. While nothing is known of the path, as before its first check or while
  a send waits for its answer, that's fine for the heartbeat until its own time limit.

`Look.ready` is the runner's part alone, for `/health/ready`. `Look.whole` is all of it, for the
heartbeat: a process that waits for the lock couldn't check there, so it never says that all is well
for a runner in another process that has hung.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final

from sds.checks.result import Answer, Result, combine
from sds.instance.off_the_loop import NotConnectedYetError, Reports
from sds.orchestrator.stop import Switch

RUNNER: Final = "the runner"
STOP: Final = "the Warden's stop"
WHOLE: Final = "the instance's runner, lanes, and alerts"


class RunnerState(Enum):
    IN_TIME = "its passes finish in time"
    FIRST = "its first pass hasn't finished yet"
    WAITS = "it waits for the record's lock, which another runner holds"
    LATE = "no pass has finished in time"


class LaneState(Enum):
    IN_TIME = "its last run finished in time"
    FIRST = "its first run hasn't finished yet"
    HELD = "the Warden's stop holds it"
    LATE = "late: a run took longer than its time limit"
    RAISED = "failed: its last run raised"


_RUNNERS: Final = {
    RunnerState.IN_TIME: Answer.PASSED,
    RunnerState.FIRST: Answer.COULDNT_CHECK,
    RunnerState.WAITS: Answer.PASSED,
    RunnerState.LATE: Answer.FAILED,
}
_LANES: Final = {
    LaneState.IN_TIME: Answer.PASSED,
    LaneState.FIRST: Answer.COULDNT_CHECK,
    LaneState.HELD: Answer.PASSED,
    LaneState.LATE: Answer.FAILED,
    LaneState.RAISED: Answer.FAILED,
}


@dataclass(frozen=True)
class Look:
    """What's known of the runner now. `stop` is None before the runner's first read of it.
    `alerts_in_time` says that `alerts` hasn't been couldn't check for longer than it may be."""

    runner: RunnerState
    lanes: Mapping[str, LaneState]
    stop: Switch | None
    alerts: Result
    alerts_in_time: bool = True

    @property
    def ready(self) -> Result:
        return _result(RUNNER, _RUNNERS[self.runner], self.runner.value)

    @property
    def whole(self) -> Result:
        waits = self.runner is RunnerState.WAITS
        runner = Result(RUNNER, Answer.COULDNT_CHECK, self.runner.value) if waits else self.ready
        lanes = (_result(name, _LANES[state], state.value) for name, state in self.lanes.items())
        unknown = self.alerts.answer is Answer.COULDNT_CHECK and self.alerts_in_time
        alerts = () if unknown else (self.alerts,)
        each = (runner, self._stop(), *lanes, *alerts)
        reason = "; ".join(f"{one.check}: {one.reason}" for one in each if one.reason)
        return Result(WHOLE, combine(WHOLE, each).answer, reason)

    def _stop(self) -> Result:
        if self.stop is None:
            return Result(STOP, Answer.COULDNT_CHECK, "it hasn't been read yet")
        fine = self.stop is not Switch.UNREADABLE
        return _result(STOP, Answer.PASSED if fine else Answer.COULDNT_CHECK, self.stop.value)


def _result(check: str, answer: Answer, reason: str) -> Result:
    return Result(check, answer, "" if answer is Answer.PASSED else reason)


@dataclass(frozen=True)
class Limits:
    """In seconds: `a_pass` from the end of one pass to the end of the next, the wait between them
    included; `a_lane` for one run of a lane; and `alerts` for a path nothing is known of."""

    a_pass: float
    a_lane: float
    alerts: float


class TimedLane[R]:
    """`lane`, each run of it timed. It stands inside whatever runs the lane off the loop. `limit`
    is in seconds."""

    def __init__(self, lane: Reports[R], limit: float, now: Callable[[], float]) -> None:
        self.lane = lane
        self._limit = limit
        self._now = now
        self._began: float | None = None
        self._last = LaneState.FIRST
        # When the first of the runs that found no connection began, since one last ran.
        self._unconnected: float | None = None

    def report(self, now: datetime) -> Sequence[R]:
        self._began = began = self._now()
        try:
            reports = self.lane.report(now)
            in_time = self._now() - began <= self._limit
            self._last = LaneState.IN_TIME if in_time else LaneState.LATE
            self._unconnected = None
        except NotConnectedYetError:
            # Not swallowed: raised on. The lane never ran, so its last run stands until its limit.
            if self._unconnected is None:
                self._unconnected = began
            elif self._now() - self._unconnected > self._limit:
                self._last = LaneState.LATE
            raise
        except Exception:
            # Not swallowed: raised on, once it's known.
            self._last = LaneState.RAISED
            self._unconnected = None
            raise
        finally:
            self._began = None
        return reports

    def hold(self) -> None:
        """The Warden's stop holds the lane, so it isn't waiting for a connection."""
        self._unconnected = None

    def state(self, *, held: bool) -> LaneState:
        began = self._began
        if began is not None and self._now() - began > self._limit:
            return LaneState.LATE
        mended = self._last not in (LaneState.LATE, LaneState.RAISED)
        return LaneState.HELD if held and mended else self._last


class RunnerHealth:
    """`alerts` says whether the runner's alerts arrive. `now` gives the seconds of a clock that
    only goes forward; only a test gives another."""

    def __init__(
        self,
        limits: Limits,
        alerts: Callable[[], Result],
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limits = limits
        self._book = alerts
        self._now = now
        # The runner's last state and when it began, written together so a read never sees half.
        self._runner = (RunnerState.FIRST, now())
        # When the alerts' path was last known to work or to fail, or could first be checked.
        self._alerts_known = now()
        self._waiting_alerts: Callable[[], Result] | None = None
        self._stop: Switch | None = None
        self._lanes: dict[str, TimedLane] = {}
        self._held: set[str] = set()

    def timed[R](self, name: str, lane: Reports[R], limit: float | None = None) -> TimedLane[R]:
        """`lane`, timed under `name`, by `limit` when it has one of its own. Every lane is given
        before the first `look`."""
        timed = TimedLane(lane, self._limits.a_lane if limit is None else limit, self._now)
        self._lanes[name] = timed
        return timed

    def asks_for_the_lock(self, alerts: Callable[[], Result]) -> None:
        """The runner begins to ask for the record's lock, and its alerts go to a book of their own
        until it holds it."""
        self._waiting_alerts = alerts

    def waits(self) -> None:
        """Another runner holds the record's lock, by an ask for it just now."""
        self._runner = (RunnerState.WAITS, self._now())

    def holds_the_lock(self) -> None:
        self._waiting_alerts = None
        self._alerts_known = self._now()
        self._runner = (RunnerState.FIRST, self._now())

    def pass_finished(self) -> None:
        self._runner = (RunnerState.IN_TIME, self._now())

    def stop_read(self, switch: Switch) -> None:
        self._stop = switch

    def lane_held(self, name: str, held: bool) -> None:
        """Whether the Warden's stop holds the lane in this pass."""
        (self._held.add if held else self._held.discard)(name)
        if held and name in self._lanes:
            self._lanes[name].hold()

    def alerts(self) -> Result:
        """Whether the alerts of the runner arrive, in its own book and, while it waits for the
        lock, in that wait's."""
        own, waiting = self._book(), self._waiting_alerts
        return own if waiting is None or own.answer is Answer.FAILED else waiting()

    def look(self) -> Look:
        state, at = self._runner
        if self._now() - at > self._limits.a_pass:
            state = RunnerState.LATE
        lanes = {name: lane.state(held=name in self._held) for name, lane in self._lanes.items()}
        alerts = self.alerts()
        if alerts.answer is not Answer.COULDNT_CHECK:
            self._alerts_known = self._now()
        in_time = self._now() - self._alerts_known <= self._limits.alerts
        return Look(state, lanes, self._stop, alerts, in_time)
