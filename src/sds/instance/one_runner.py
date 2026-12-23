"""One runner for each record (rule 21).

`OneRunner.run` takes the record's runner lock (`sds.record.runner_lock`) before the runner's first
pass, and holds it for the runner's whole life. The web application is served beside it whether or
not the lock is held, so in a rolling deploy the new container answers while the old one still acts.

- **Waiting.** While another runner holds the lock, it's asked for again every `POLL` seconds, and
  nothing else is done, until it's taken or the process is asked to end. When the record can't be
  asked, that's raised as an alert, since no other runner may be there to raise it, and it's asked
  again after the time between passes. So is a wait that has lasted `LONG_WAIT`: no work waits
  silently. That's the one alert a runner without the lock sends, on a book of its own
  (`sds.instance.alert_book`), so it's sent again as any open condition is; the works' and the
  lanes' alerts are the acting runner's alone.
- **While it waits,** health says so (`sds.instance.runner_health`), and hears of an alert on that
  book that didn't arrive.
- **Losing it.** `Acting` finds the loss before the next act, and `run` looks before each pass. The
  runner ends, waits for nothing, and `run` raises, so the process exits non-zero and the hosting
  starts it again. What this process holds in memory may be behind what another runner did since,
  so it never takes the lock a second time.
- **Being asked to end.** The loop ends between works. The work under way and the alerts still
  queued run to their end, their replies are kept, and only then is the lock let go, so the next
  runner never asks what this one is still asking. The one ask not waited for is the record's own
  backup, which the next runner asks again with the same ask id. A model's attempt ends at its next
  send. When the hosting ends the process before that, the lock's connection ends with it.
"""

import threading
from collections.abc import Callable
from datetime import datetime
from typing import Final

import structlog
from sqlalchemy import Engine

from sds.instance.acting import Acting, NotTheRunnerError
from sds.instance.alarm import SendsAlerts
from sds.instance.alert_book import AlertBook
from sds.instance.alert_keys import lock_key
from sds.instance.off_the_loop import NotConnectedYetError, the_loop
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert, send_alert
from sds.instance.wiring import Wired
from sds.orchestrator.says_why import named
from sds.record.runner_lock import RunnerLock

LOG = structlog.get_logger(__name__)

POLL: Final = 1.0
# Longer than any one call may take, so a runner that ends well is never raised.
LONG_WAIT: Final = 7200.0


class OneRunner:
    """`sender` sends an alert whether or not the lock is held. `poll` is the seconds between asks
    for the lock; only a test gives another."""

    def __init__(
        self,
        wired: Wired,
        clock: Callable[[], datetime],
        *,
        lock: RunnerLock,
        acting: Acting,
        engine: Engine,
        sender: SendsAlerts,
        poll: float = POLL,
    ) -> None:
        self.wired = wired
        self._clock = clock
        self._lock = lock
        self._acting = acting
        self._engine = engine
        self._alerts = AlertBook(sender, clock, wired.sender.every)
        self._poll = poll

    def run(self, ending: threading.Event) -> None:
        """Until `ending` is set, by the process or by the loss of the lock, which raises
        `NotTheRunnerError`."""
        if not self._taken(ending):
            LOG.info("the runner ended before it held the record's lock")
            return
        self._acting.begin(ending)
        self.wired.health.holds_the_lock()
        LOG.info("the runner holds the record's lock")

        def wait(seconds: float) -> bool:
            return ending.wait(seconds) or not self._acting.may_act()

        runner = Runner(self.wired, self._clock, wait=wait, connected=self._connected)
        runner.run(ending)
        if self._acting.lost:
            raise NotTheRunnerError("the record's runner lock was lost")
        runner.finish()
        self._lock.release()
        LOG.info("the runner let the record's lock go")

    def _connected(self) -> None:
        """Raises unless the record has a connection the loop can use now."""
        with self._engine.connect():
            pass

    def _taken(self, ending: threading.Event) -> bool:
        waited, raise_at, try_at = 0.0, LONG_WAIT, 0.0
        self.wired.health.asks_for_the_lock(self._alerts.path)
        while not ending.is_set():
            pause = self._poll
            try:
                with the_loop():
                    if self._lock.take():
                        return True
                self.wired.health.waits()
                if not waited:
                    LOG.info("the runner waits for the record's lock, which another holds")
                if waited >= raise_at:
                    raise_at = waited + self.wired.every
                    self._alert("another runner has held it for hours")
            except NotConnectedYetError:
                # Not swallowed: the connection is still being opened, and is asked for again.
                LOG.info("the runner waits for a connection to the record")
            except Exception as error:
                # Not swallowed: logged and raised as an alert, by the error's type and the reasons
                # it says in SDS's own words, and asked again.
                LOG.error("the record's lock couldn't be asked for", error=type(error).__name__)
                self._alert(f"the record couldn't be asked: {named(error)}")
                pause = self.wired.every
            if waited >= try_at:
                try_at = waited + self.wired.every
                self._alerts.end_of_pass()
            waited += pause
            ending.wait(pause)
        return False

    def _alert(self, why: str) -> None:
        send_alert(
            self._alerts,
            lock_key(self.wired.instance),
            RunnerAlert.LOCK_NOT_TAKEN,
            f"The instance's runner can't take the record's lock, so no work moves: {why}.",
        )
