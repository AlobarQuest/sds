"""A backup's ask and a migrations' run's ask, off the runner's loop (house rule 5; D-172; rules 6,
21, 35).

The landlord answers a backup's ask only once the dump is stored, which can take as long as
`landlord_backup.BACKUP_TIMEOUT`, and a run's ask only once the image is built and the run ended,
which can take as long as `landlord_migrate.MIGRATE_TIMEOUT`. So the runner's loop never waits on
one: `BackupsOffTheLoop` stands in front of the secret store station, and sends each such ask to it
off the loop, at most one in flight for the instance. Every other ask goes to the station as it
is. Below, "a backup's ask" is either.

- The first call for a backup's ask starts it, through `start`, and replies None, so the step waits
  and the loop goes on: it reads the Warden's stop and runs the other lanes. While one is in flight,
  a call for any backup's ask starts nothing and replies None.
- Once it's done, the next call for that ask gives its reply, or raises what the station raised,
  which the conveyor raises for the work, as it does for any station.
- `finished` gives a done ask's reply and never sends anything, so a step under the Warden's stop
  can keep it: an ask already sent can't be taken back, so it finishes, and the record says what
  happened (rule 6). After a stop nothing new is sent, since a step reads the stop before any call.

By default an ask runs on a daemon thread, so the instance can end while one is in flight. Its reply
is then lost, and the next step after the start asks again with the same ask id, which the landlord
answers with its first reply, dumping or running nothing again (rule 21).
"""

import threading
from collections.abc import Callable

from sds.checks.json_object import object_from
from sds.identity_and_secrets import backup_call, migrate_call
from sds.orchestrator.calls import Asked, ModuleCall, Reply
from sds.orchestrator.stations import Station

type Starts = Callable[[Callable[[], None]], None]


def on_a_thread(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name="a backup's ask", daemon=True).start()


class BackupsOffTheLoop:
    """`station` is the secret store station. `start` runs what it's given off the loop."""

    def __init__(self, station: Station, *, start: Starts = on_a_thread) -> None:
        self._station = station
        self._start = start
        self._lock = threading.Lock()
        self._in_flight: tuple[str, str] | None = None
        self._done: dict[tuple[str, str], Reply | Exception | None] = {}

    def call(self, asked: Asked, /) -> Reply | None:
        key = _backup_key(asked)
        if key is None:
            return self._station.call(asked)
        with self._lock:
            done = self._done.pop(key, None)
            if done is None and self._in_flight is None:
                self._in_flight = key
                try:
                    self._start(lambda: self._ask(key, asked))
                except BaseException:
                    # Not swallowed: raised, once the slot is free, so the next step asks again.
                    self._in_flight = None
                    raise
        if isinstance(done, Exception):
            raise done
        return done

    def finished(self, asked: Asked) -> Reply | None:
        """The reply to a backup's ask that's done, or None. Sends nothing."""
        key = _backup_key(asked)
        with self._lock:
            done = None if key is None else self._done.get(key)
            if key is None or not isinstance(done, Reply):
                return None
            del self._done[key]
            return done

    def _ask(self, key: tuple[str, str], asked: Asked) -> None:
        """Ask the station, and keep what it gave. The slot is freed whatever happens, so one ask
        that ends badly never holds back the next."""
        done: Reply | Exception | None = None
        try:
            done = self._station.call(asked)
        except Exception as error:
            # Not swallowed: kept, and raised at the work's next step, which the runner logs and
            # raises as an alert, as for any station that raises.
            done = error
        finally:
            with self._lock:
                self._done[key] = done
                self._in_flight = None


def _backup_key(asked: Asked) -> tuple[str, str] | None:
    """The work and the ask, for a backup's or a run's ask; None for any other."""
    call = asked.call
    if not isinstance(call, ModuleCall) or type(call.ask) is not str:
        return None
    body = object_from(call.ask)
    if body is None or frozenset(body) not in (backup_call.ASK_KEYS, migrate_call.ASK_KEYS):
        return None
    return asked.work, call.ask
