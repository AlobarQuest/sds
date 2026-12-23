"""The runner's long work, off its loop (rules 6, 21, 35; house rule 5; D-172).

A model's attempt can take hours, a backup's ask as long as its dump, and any other call outside the
instance can pass a minute, since it waits out its own time limit, and some send several requests or
try one again. The runner's loop never waits on one to the end. `Background` is the one place such
work runs: each piece on a daemon thread of its own, at most `Lane.most` at once in each lane, and
at most one at once for each owner, so one work never runs twice at once. Three things stand in
front of it:

- `StationOffTheLoop`, in front of a station: the model's, and each module's that reaches outside
  the instance. The owner is the work.
- `ReporterOffTheLoop`, in front of a reporter that reaches outside. The owner is the reporter.
- `SenderOffTheLoop`, in front of the alert sender. The owner is the alert's key.

What each does with a call:

- The first call starts the work. In a lane that `waits`, the call then waits for it, for at most
  `GRACE` seconds, so a quick answer is given at once and the flow goes on in the same pass. In any
  other lane it never waits.
- While the work runs, or its lane is full, a call starts nothing and gives no answer yet, so the
  step waits and the loop goes on: it reads the Warden's stop, steps the other works, runs the
  lanes, and sends the alarm.
- Once it's done, the next call for the same thing gives its answer, or raises what it raised, which
  the runner logs and raises as an alert. What was raised is also logged as it happens, by its type
  alone, in case no call comes.
- `finished` gives a done answer and never starts anything, so a step or a pass under the Warden's
  stop can keep it: an ask already sent can't be taken back, so it finishes, and the record says
  what happened (rule 6). Nothing new starts under the stop, since the stop is read before any call.

The instance can end while work is under way. Its answer is then lost, and the next start asks
again, which each station answers without acting twice (rule 21): the landlord by the ask's id, and
the model loop from its sends in the record.
"""

import threading
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol, cast, runtime_checkable

import structlog

from sds.checks.json_object import object_from
from sds.identity_and_secrets import backup_call, migrate_call
from sds.instance.alarm import SendsAlerts
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.orchestrator.calls import Asked, ModelCall, ModuleCall, Reply
from sds.orchestrator.stations import Station

LOG = structlog.get_logger(__name__)

THREAD: Final = "off the runner's loop"
# The most seconds a call in a lane that waits holds the loop.
GRACE: Final = 5.0
NOT_KNOWN_TO_BE_SENT: Final = "alert-hub hasn't answered this alert, or those before it, yet"

type Starts = Callable[[Callable[[], None]], None]


@dataclass(frozen=True)
class Lane:
    """One kind of work: how many run at once, and whether a call waits `GRACE` for its answer."""

    name: str
    most: int
    waits: bool


MODEL_CALLS: Final = Lane("a model's call", most=2, waits=False)
# A backup's ask, or a migrations' run's: the landlord answers one only once it's all done.
BACKUPS: Final = Lane("a backup's or a migrations' run's ask", most=1, waits=False)
MODULE_CALLS: Final = Lane("a module's call", most=4, waits=True)
REPORTS: Final = Lane("a report", most=5, waits=True)
ALERTS: Final = Lane("an alert's send", most=2, waits=True)


def on_a_thread(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name=THREAD, daemon=True).start()


@dataclass(frozen=True)
class _Raised:
    error: Exception


class Background:
    """`start` runs what it's given off the loop. `grace` is the seconds a call in a lane that
    waits holds the loop. Only a test gives either."""

    def __init__(self, *, start: Starts = on_a_thread, grace: float = GRACE) -> None:
        self._start = start
        self._grace = grace
        self._lock = threading.Lock()
        self._running: dict[Hashable, Lane] = {}
        self._done: dict[Hashable, object] = {}

    def ask[T](
        self, lane: Lane, owner: Hashable, key: Hashable, act: Callable[[], T | None]
    ) -> T | None:
        """`act`'s answer for `key`, once it's done, or None. It raises what `act` raised. An `act`
        that gives None has no answer yet, so a later call runs it again."""
        with self._lock:
            if key in self._done:
                return cast("T | None", self._given(key))
            if owner in self._running or self._full(lane):
                return None
            self._running[owner] = lane
        ended = threading.Event()
        try:
            self._start(lambda: self._run(lane, owner, key, act, ended))
        except BaseException:
            # Not swallowed: raised, once the slot is free, so the next call starts it again.
            with self._lock:
                self._running.pop(owner, None)
            raise
        if not (lane.waits and ended.wait(self._grace)):
            return None
        with self._lock:
            return cast("T | None", self._given(key)) if key in self._done else None

    def finished(self, key: Hashable) -> object | None:
        """The answer for `key` that's done, or None. Starts nothing, and leaves what was raised
        for the next `ask`."""
        with self._lock:
            if isinstance(self._done.get(key), _Raised):
                return None
            return self._done.pop(key, None)

    def _full(self, lane: Lane) -> bool:
        return sum(1 for running in self._running.values() if running == lane) >= lane.most

    def _given(self, key: Hashable) -> object:
        done = self._done.pop(key)
        if isinstance(done, _Raised):
            raise done.error
        return done

    def _run(
        self,
        lane: Lane,
        owner: Hashable,
        key: Hashable,
        act: Callable[[], object | None],
        ended: threading.Event,
    ) -> None:
        """The slot is freed whatever happens, so work that ends badly never holds back the next."""
        done: object | None = None
        try:
            done = act()
        except Exception as error:
            # Not swallowed: logged by its type, since its text can hold a secret, and kept, to be
            # raised at the next call.
            LOG.warning("work off the loop raised", lane=lane.name, error=type(error).__name__)
            done = _Raised(error)
        finally:
            with self._lock:
                if done is not None:
                    self._done[key] = done
                del self._running[owner]
            ended.set()


class StationOffTheLoop:
    """`station`, each call to it run by `background`. The same call is the same work, stage, round,
    name, and ask; what else a station is told, such as the cost left, isn't what makes it one."""

    def __init__(self, station: Station, background: Background) -> None:
        self._station = station
        self._background = background

    def call(self, asked: Asked, /) -> Reply | None:
        return self._background.ask(
            lane_of(asked), ("work", asked.work), _key(asked), lambda: self._station.call(asked)
        )

    def finished(self, asked: Asked) -> Reply | None:
        """The reply to a call that's done, or None. Sends nothing."""
        return cast("Reply | None", self._background.finished(_key(asked)))


def lane_of(asked: Asked) -> Lane:
    call = asked.call
    if isinstance(call, ModelCall):
        return MODEL_CALLS
    body = object_from(call.ask) if type(call.ask) is str else None
    if isinstance(call, ModuleCall) and body is not None:
        if frozenset(body) in (backup_call.ASK_KEYS, migrate_call.ASK_KEYS):
            return BACKUPS
    return MODULE_CALLS


def _key(asked: Asked) -> Hashable:
    return ("work", asked.work, asked.stage, asked.round, asked.call.name, asked.call.ask)


class Reports[R](Protocol):
    def report(self, now: datetime) -> Sequence[R]: ...


@runtime_checkable
class KeepsReports(Protocol):
    """A reporter that may hold the reports of a run it started before."""

    def finished(self) -> Sequence[object]:
        """The reports of a run that's done, or none. Starts nothing."""
        ...


class ReporterOffTheLoop[R]:
    """`reporter`, each run of it run by `background`, one at a time. A run that's done gives its
    reports at the next pass, and the pass after starts the next run."""

    def __init__(self, reporter: Reports[R], background: Background) -> None:
        self.reporter = reporter
        self._background = background
        self._key = ("reporter", id(self))

    def report(self, now: datetime) -> Sequence[R]:
        reports = self._background.ask(
            REPORTS, self._key, self._key, lambda: self.reporter.report(now)
        )
        return () if reports is None else reports

    def finished(self) -> Sequence[R]:
        return cast("Sequence[R]", self._background.finished(self._key) or ())


class SenderOffTheLoop:
    """`sender`, each send run by `background`. A send not answered within the grace goes on, and is
    couldn't send, since its answer isn't known. That answer is never given to a later send, so an
    alert raised again is always sent again, as a repeat by its key."""

    def __init__(self, sender: SendsAlerts, background: Background) -> None:
        self._sender = sender
        self._background = background

    def send(self, alert: Alert) -> SendAnswer:
        answers: list[SendAnswer] = []

        def send() -> None:
            answers.append(self._sender.send(alert))

        self._background.ask(ALERTS, ("alert", alert.key), object(), send)
        if not answers:
            return SendAnswer(Send.COULDNT_SEND, reason=NOT_KNOWN_TO_BE_SENT)
        return answers[0]
