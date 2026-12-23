"""The instance's heartbeat, whose alerts reach the Warden when the instance can't send one itself.

`sds.identity_and_secrets.heartbeat` says what each beat sends and what its address is; this is that
heartbeat under the instance's name, on the instance's log. Each beat sends what the runner's health
as a whole calls for (`sds.instance.runner_health.Look.whole`), and the log says which lane was late
or failed.

It runs on a thread of its own and asks the runner nothing, so a hung pass can neither hold a beat
up nor keep a success going. It isn't held by the record's lock or the Warden's stop: a beat
reports, and doesn't act.
"""

import threading
from collections.abc import Callable
from typing import Final

import structlog

from sds.checks.result import Result
from sds.identity_and_secrets.heartbeat import Heartbeat
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile

LOG = structlog.get_logger(__name__)

HEADERS: Final = {"User-Agent": "sds-instance/1"}


def _log(event: str, **fields: object) -> None:
    LOG.warning(event, **fields)


def instances_heartbeat(placed: PlacedFile, outbound: Outbound) -> Heartbeat:
    return Heartbeat(placed, outbound, headers=HEADERS, log=_log)


class Beats:
    """Sends `heartbeat` for what `health` gives, now and again every `every` seconds."""

    def __init__(self, heartbeat: Heartbeat, health: Callable[[], Result], every: float) -> None:
        self._heartbeat = heartbeat
        self._health = health
        self._every = every

    def run(self, ending: threading.Event) -> None:
        """Until `ending` is set."""
        while True:
            try:
                self._heartbeat.beat(self._health())
            except Exception as error:
                # Not swallowed: logged by the error's type, and the next beat tries again.
                LOG.error("a heartbeat failed", error=type(error).__name__)
            if ending.wait(self._every):
                return

    def start(self, ending: threading.Event) -> None:
        """Runs on a daemon thread, so a send that's under way never holds the process's end."""
        threading.Thread(target=self.run, args=(ending,), name="heartbeat", daemon=True).start()
