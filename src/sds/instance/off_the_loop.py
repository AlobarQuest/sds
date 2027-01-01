"""The runner's long work, off its loop (rules 6, 21, 35; house rule 5; D-172).

A model's attempt can take hours, a backup's ask as long as its dump, a launch's start as long as
its commit's copy and its image's pull, and any other call outside the instance can pass a minute,
since it waits out its own time limit, and some send several requests or try one again. The runner's
loop never waits on one to the end. `Background` is the one place such work runs: each piece on a
daemon thread of its own, at most `Lane.most` at once in each lane, and at most one at once for each
owner, so one work never runs twice at once. Four things stand in front of it:

- `StationOffTheLoop`, in front of a station: the model's, and each module's that reaches outside
  the instance. The owner is the work.
- `ReporterOffTheLoop`, in front of a reporter that reaches outside. The owner is the reporter.
- `SenderOffTheLoop`, in front of the alert sender. The owner is the alert's key.
- `ConnectionsOffTheLoop`, in front of what opens a connection to the record, since its password is
  read from Bitwarden. Only the loop's own connections go through it (`the_loop`): any other thread
  opens its own where it stands.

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
- `finished` gives a done answer, or raises what was raised, and never starts anything, so a step or
  a pass under the Warden's stop can keep it: an ask already sent can't be taken back, so it
  finishes, and the record says what happened (rule 6). Nothing new starts under the stop, since the
  stop is read before any call, and a call that finds its lane full isn't kept to start later.
- `under_way` says whether a call is running now, so work that was cancelled or closed meanwhile
  waits for its reply before it goes on.

Only a lane that `queues`, the alerts', keeps what finds it full, and starts it once a slot is free:
an alert reports and doesn't act, so the stop doesn't hold it, and some are raised once.

A runner asked to end waits for the work under way, and every alert queued, to end
(`wait_until_idle`), and then keeps the replies that are done. It doesn't wait for the one lane that
isn't `held_for`, the record's own backup. When the process is ended before an answer comes, the
answer is lost, and the next start asks again, which each station answers without acting twice
(rule 21): the landlord by the ask's id, or with the launch that stands, and the model loop from its
sends in the record.
"""

import threading
import time
from collections.abc import Callable, Hashable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol, cast, runtime_checkable

import structlog

from sds.checks.json_object import object_from
from sds.identity_and_secrets import backup_call, deploy_call, migrate_call
from sds.identity_and_secrets.landlord_launch import START_KEYS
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
    """One kind of work: how many run at once, whether a call waits `GRACE` for its answer, and
    whether what finds the lane full is kept, to start once a slot is free. `held_for` says whether
    a runner asked to end waits for it. `turn` names the turns it takes: lanes that name
    the same one take them together, and each has the same `most`."""

    name: str
    most: int
    waits: bool
    queues: bool = False
    held_for: bool = True
    turn: str | None = None

    @property
    def turns(self) -> str:
        return self.turn or self.name


MODEL_CALLS: Final = Lane("a model's call", most=2, waits=False)
# A backup's ask, or a migrations' run's: the landlord answers one only once it's all done.
BACKUPS: Final = Lane("a backup's or a migrations' run's ask", most=1, waits=False)
# The ask for the record's own backup, which can take `landlord_backup.BACKUP_TIMEOUT`. It takes
# turns with the members', since the landlord runs one backup at a time. The next start asks again
# with the same ask id, so a runner asked to end doesn't wait for it.
RECORD_BACKUP: Final = Lane(
    "the record's backup", most=1, waits=True, held_for=False, turn=BACKUPS.turns
)
# The landlord answers a start only once the commit is copied and the image pulled, up to
# `landlord_launch.START_TIMEOUT`, so starts never fill the lane every other call shares.
STARTS: Final = Lane("a launch's start", most=1, waits=False)
# The landlord answers a deploy of an app whose image it builds only once the app runs it, up to
# `landlord_deploy.DEPLOY_TIMEOUT`, so deploys never fill the lane every other call shares either.
DEPLOYS: Final = Lane("a deploy's ask", most=2, waits=True)
MODULE_CALLS: Final = Lane("a module's call", most=4, waits=True)
# One slot for each reporter the wiring runs off the loop, so one that hangs holds back no other.
REPORTS: Final = Lane("a report", most=7, waits=True)
ALERTS: Final = Lane("an alert's send", most=2, waits=True, queues=True)
CONNECTIONS: Final = Lane("a connection to the record", most=1, waits=True)

# The seconds a connection opened for the loop is kept for it, from when it began to open. Opening
# one can take as long as Bitwarden's longest read, 360 seconds.
KEPT_FOR: Final = 600.0
# The seconds a slow send's answer is kept for the next pass, which starts within an hour.
KEPT_ANSWER_FOR: Final = 7200.0

_HERE = threading.local()


@contextmanager
def the_loop() -> Iterator[None]:
    """Marks what this thread does inside it as the runner's loop's."""
    _HERE.is_the_loop = True
    try:
        yield
    finally:
        _HERE.is_the_loop = False


class NotConnectedYetError(Exception):
    """The loop needs a new connection to the record, and it's still being opened off the loop. A
    later pass finds it open."""


def on_a_thread(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name=THREAD, daemon=True).start()


@dataclass(frozen=True)
class _Raised:
    error: Exception


@dataclass(frozen=True)
class _Piece:
    """One piece of work, and the event set once it has ended."""

    lane: Lane
    owner: Hashable
    key: Hashable
    act: Callable[[], object | None]
    ended: threading.Event


class Background:
    """`start` runs what it's given off the loop. `grace` is the seconds a call in a lane that
    waits holds the loop. Only a test gives either."""

    def __init__(self, *, start: Starts = on_a_thread, grace: float = GRACE) -> None:
        self._start = start
        self._grace = grace
        self._lock = threading.Lock()
        self._freed = threading.Condition(self._lock)
        self._running: dict[Hashable, _Piece] = {}
        self._queued: list[_Piece] = []
        self._done: dict[Hashable, object] = {}

    def ask[T](
        self, lane: Lane, owner: Hashable, key: Hashable, act: Callable[[], T | None]
    ) -> T | None:
        """`act`'s answer for `key`, once it's done, or None. It raises what `act` raised. An `act`
        that gives None has no answer yet, so a later call runs it again."""
        piece = _Piece(lane, owner, key, act, threading.Event())
        with self._lock:
            if key in self._done:
                return cast("T | None", self._given(key))
            if not self._may_start(piece):
                if lane.queues and all(queued.key != key for queued in self._queued):
                    self._queued.append(piece)
                return None
            self._running[owner] = piece
        self._start_piece(piece)
        if not (lane.waits and piece.ended.wait(self._grace)):
            return None
        with self._lock:
            return cast("T | None", self._given(key)) if key in self._done else None

    def finished(self, key: Hashable) -> object | None:
        """The answer for `key` that's done, or None. It raises what was raised. Starts nothing."""
        with self._lock:
            return self._given(key) if key in self._done else None

    def under_way(self, key: Hashable) -> bool:
        """Whether the work for `key` is running now."""
        with self._lock:
            return any(running.key == key for running in self._running.values())

    def wait_until_idle(self) -> None:
        """Wait until nothing runs but what no one waits for. Whatever is queued starts as slots
        free, so it has run too."""
        with self._freed:
            self._freed.wait_for(
                lambda: not any(running.lane.held_for for running in self._running.values())
            )

    def _may_start(self, piece: _Piece) -> bool:
        turns = piece.lane.turns
        in_the_lane = sum(running.lane.turns == turns for running in self._running.values())
        return piece.owner not in self._running and in_the_lane < piece.lane.most

    def _start_piece(self, piece: _Piece) -> None:
        try:
            self._start(lambda: self._run(piece))
        except BaseException:
            # Not swallowed: raised, once the slot is free, so the next call starts it again.
            with self._lock:
                self._running.pop(piece.owner, None)
                self._freed.notify_all()
            raise

    def _given(self, key: Hashable) -> object:
        done = self._done.pop(key)
        if isinstance(done, _Raised):
            raise done.error
        return done

    def _run(self, piece: _Piece) -> None:
        """The slot is freed whatever happens, so work that ends badly never holds back the next.
        The first queued piece that may start then does."""
        done: object | None = None
        following: _Piece | None = None
        try:
            done = piece.act()
        except Exception as error:
            # Not swallowed: logged by its type, since its text can hold a secret, and kept, to be
            # raised at the next call.
            LOG.warning(
                "work off the loop raised", lane=piece.lane.name, error=type(error).__name__
            )
            done = _Raised(error)
        finally:
            with self._lock:
                if done is not None:
                    self._done[piece.key] = done
                del self._running[piece.owner]
                following = next(filter(self._may_start, self._queued), None)
                if following is not None:
                    self._queued.remove(following)
                    self._running[following.owner] = following
                self._freed.notify_all()
            piece.ended.set()
        if following is not None:
            try:
                self._start_piece(following)
            except Exception as error:
                # Not swallowed: logged, since this thread has no caller to raise it to.
                kind = type(error).__name__
                LOG.error("queued work couldn't start", lane=following.lane.name, error=kind)


class StationOffTheLoop:
    """`station`, each call to it run by `background`. The same call is the same work, stage, round,
    name, and ask; what else a station is told, such as the cost left, isn't what makes it one.

    A reply it gives is kept until `dealt_with` says the record holds it, or a stop that refuses it.
    The same call asked again before that means the entry couldn't be added, such as when the record
    didn't answer: the reply is given again, so nothing is asked or paid for twice. After it, the
    same call is a retry, and the station is asked again. Each work has one reply kept at most, the
    last given."""

    def __init__(self, station: Station, background: Background) -> None:
        self._station = station
        self._background = background
        self._given: dict[str, tuple[Hashable, Reply]] = {}

    def call(self, asked: Asked, /) -> Reply | None:
        return self._given_before(asked) or self._give(
            asked,
            self._background.ask(
                lane_of(asked), ("work", asked.work), _key(asked), lambda: self._station.call(asked)
            ),
        )

    def finished(self, asked: Asked) -> Reply | None:
        """The reply to a call that's done, or None. It raises what the call raised. Sends
        nothing."""
        return self._given_before(asked) or self._give(
            asked, cast("Reply | None", self._background.finished(_key(asked)))
        )

    def _given_before(self, asked: Asked) -> Reply | None:
        key, reply = self._given.get(asked.work, (None, None))
        return reply if key == _key(asked) else None

    def _give(self, asked: Asked, reply: Reply | None) -> Reply | None:
        if reply is not None:
            self._given[asked.work] = (_key(asked), reply)
        return reply

    def dealt_with(self, asked: Asked) -> None:
        """The record has dealt with the reply to `asked`, so it's kept no longer."""
        if self._given_before(asked) is not None:
            del self._given[asked.work]

    def under_way(self, asked: Asked) -> bool:
        return self._background.under_way(_key(asked))


def lane_of(asked: Asked) -> Lane:
    call = asked.call
    if isinstance(call, ModelCall):
        return MODEL_CALLS
    body = object_from(call.ask) if type(call.ask) is str else None
    if isinstance(call, ModuleCall) and body is not None:
        if frozenset(body) in (backup_call.ASK_KEYS, migrate_call.ASK_KEYS):
            return BACKUPS
        if frozenset(body) == START_KEYS:
            return STARTS
        if frozenset(body) == deploy_call.ASK_KEYS:
            return DEPLOYS
    return MODULE_CALLS


def _key(asked: Asked) -> Hashable:
    return ("work", asked.work, asked.stage, asked.round, asked.call.name, asked.call.ask)


class Reports[R](Protocol):
    def report(self, now: datetime) -> Sequence[R]: ...


@runtime_checkable
class KeepsReports(Protocol):
    """A reporter that may hold the reports of a run it started before."""

    def finished(self) -> Sequence[object]:
        """The reports of a run that's done, or none. Raises what the run raised. Starts
        nothing."""
        ...


class ReporterOffTheLoop[R]:
    """`reporter`, each run of it run by `background`, one at a time. A run that's done gives its
    reports at the next pass, and the pass after starts the next run. `lane` is the one it runs
    in."""

    def __init__(self, reporter: Reports[R], background: Background, lane: Lane = REPORTS) -> None:
        self.reporter = reporter
        self.lane = lane
        self._background = background
        self._key = ("reporter", id(self))

    def report(self, now: datetime) -> Sequence[R]:
        reports = self._background.ask(
            self.lane, self._key, self._key, lambda: self.reporter.report(now)
        )
        return () if reports is None else reports

    def finished(self) -> Sequence[R]:
        return cast("Sequence[R]", self._background.finished(self._key) or ())


@dataclass(frozen=True)
class NotAnsweredYet(SendAnswer):
    """Couldn't send, for now: the send is under way or queued, so alert-hub may still take it."""


class SenderOffTheLoop:
    """`sender`, each send run by `background`. A send not answered within the grace goes on, and
    one that finds the lane full is sent once a slot is free. Either is `NotAnsweredYet`, since its
    answer isn't known, unless the send before it on the same key couldn't be sent: that answer
    stands until the next one is known, so sends that each fail slowly aren't silent. The same alert
    asked for while it's still being sent isn't sent again; asked for once alert-hub took it, or
    refused it as it's written, it's given that answer, once, and isn't sent again either. That
    answer is dropped when another alert is asked for on the same key, or after
    `KEPT_ANSWER_FOR`."""

    def __init__(self, sender: SendsAlerts, background: Background) -> None:
        self._sender = sender
        self._background = background
        self._answered: dict[str, tuple[Alert, SendAnswer, float]] = {}
        self._couldnt: dict[str, SendAnswer] = {}

    def send(self, alert: Alert) -> SendAnswer:
        answers: list[SendAnswer] = []

        def send() -> None:
            try:
                answer = self._sender.send(alert)
                if answer.answer is Send.COULDNT_SEND:
                    self._couldnt[alert.key] = answer
                else:
                    self._couldnt.pop(alert.key, None)
                    self._answered[alert.key] = (alert, answer, time.monotonic())
                answers.append(answer)
            except Exception as error:
                # Not swallowed: couldn't send, naming the error's type, and logged here, since no
                # one may be waiting for the answer.
                reason = f"the sender raised: {type(error).__name__}"
                LOG.error("an alert couldn't be sent", key=alert.key, reason=reason)
                self._couldnt[alert.key] = answer = SendAnswer(Send.COULDNT_SEND, reason=reason)
                answers.append(answer)

        # Asked in this order, since a send that ends has kept its answer first.
        if self._background.under_way(alert):
            return self._not_answered_yet(alert.key)
        answered, before, at = self._answered.pop(alert.key, (None, None, 0.0))
        in_time = time.monotonic() - at <= KEPT_ANSWER_FOR
        if answered == alert and before is not None and in_time:
            return before
        self._background.ask(ALERTS, ("alert", alert.key), alert, send)
        if not answers:
            return self._not_answered_yet(alert.key)
        self._answered.pop(alert.key, None)
        return answers[0]

    def _not_answered_yet(self, key: str) -> SendAnswer:
        waits = NotAnsweredYet(Send.COULDNT_SEND, reason=NOT_KNOWN_TO_BE_SENT)
        return self._couldnt.get(key, waits)


class Closes(Protocol):
    def close(self) -> None: ...


@dataclass(frozen=True)
class _Tried[C]:
    """What opening a connection came to, and when it began: a connection, or what was raised."""

    began: float
    connection: C | None = None
    error: Exception | None = None


class ConnectionsOffTheLoop:
    """Opens each connection the runner's loop needs by `background`, one at a time, so the loop
    never waits longer than the grace for one. One that opens later is given to the loop's next
    need, unless that comes so late that the connection may have ended: it's closed then, and
    another is opened."""

    def __init__(self, background: Background) -> None:
        self._background = background
        self._key = ("connection", id(self))

    def opened[C: Closes](self, open_one: Callable[[], C]) -> C:
        """The connection `open_one` opens, or what it raised. On the loop, `NotConnectedYetError`
        while it's still opening."""
        if not getattr(_HERE, "is_the_loop", False):
            return open_one()

        def tried() -> _Tried[C]:
            try:
                return _Tried(time.monotonic(), connection=open_one())
            except Exception as error:
                # Not swallowed: logged by its type, and raised at the loop's next need.
                LOG.warning("a connection didn't open", error=type(error).__name__)
                return _Tried(time.monotonic(), error=error)

        def ask() -> _Tried[C] | None:
            return self._background.ask(CONNECTIONS, self._key, self._key, tried)

        found = ask()
        if found is not None and time.monotonic() - found.began > KEPT_FOR:
            if found.connection is not None:
                found.connection.close()
            found = ask()
        if found is None:
            raise NotConnectedYetError
        if found.error is not None:
            raise found.error
        assert found.connection is not None
        return found.connection
