"""A backup's ask, a migrations' run's ask, and a launch's start, off the runner's loop (house rule
5; D-172; rules 6, 21, 35).

The landlord answers a backup's ask only once the dump is stored, which can take as long as
`landlord_backup.BACKUP_TIMEOUT`, and a run's ask only once the image is built and the run ended,
which can take as long as `landlord_migrate.MIGRATE_TIMEOUT`. It answers a start only once the
commit is copied and the image pulled, which can take as long as `landlord_launch.START_TIMEOUT`.
So the runner's loop never waits on one: `BackupsOffTheLoop` stands in front of the secret store
station, and sends each such ask to it off the loop. At most one backup or run is in flight for the
instance, and at most one start; neither holds the other back. Every other ask goes to the station
as it is. Below, "a backup's ask" is a run's too, and a start's, among starts.

- The first call for a backup's ask starts it, through `start`, and replies None, so the step waits
  and the loop goes on: it reads the Warden's stop and runs the other lanes. While one is in flight,
  a call for any backup's ask starts nothing and replies None.
- Once it's done, the next call for that ask gives its reply, or raises what the station raised,
  which the conveyor raises for the work, as it does for any station.
- `finished` gives a done ask's reply and never sends anything, so a step under the Warden's stop
  can keep it: an ask already sent can't be taken back, so it finishes, and the record says what
  happened (rule 6). After a stop nothing new is sent, since a step reads the stop before any call.

By default an ask runs on a daemon thread, so the instance can end while one is in flight. Its reply
is then lost, and once the instance is back the next step asks again, with the same ask id or for
the same launch. The landlord answers with its first reply, or the launch that stands, dumping,
running, or starting nothing again (rule 21).
"""

import threading
from collections.abc import Callable

from sds.checks.json_object import object_from
from sds.identity_and_secrets import backup_call, migrate_call
from sds.identity_and_secrets.landlord_launch import START_KEYS
from sds.orchestrator.calls import Asked, ModuleCall, Reply
from sds.orchestrator.stations import Station

type Starts = Callable[[Callable[[], None]], None]
# The work, the ask, and which asks it takes turns with: True for a start, False for the others.
type _Key = tuple[str, str, bool]


def on_a_thread(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name="a backup's ask", daemon=True).start()


class BackupsOffTheLoop:
    """`station` is the secret store station. `start` runs what it's given off the loop."""

    def __init__(self, station: Station, *, start: Starts = on_a_thread) -> None:
        self._station = station
        self._start = start
        self._lock = threading.Lock()
        self._in_flight: set[bool] = set()
        self._done: dict[_Key, Reply | Exception | None] = {}

    def call(self, asked: Asked, /) -> Reply | None:
        key = _backup_key(asked)
        if key is None:
            return self._station.call(asked)
        with self._lock:
            done = self._done.pop(key, None)
            if done is None and key[2] not in self._in_flight:
                self._in_flight.add(key[2])
                try:
                    self._start(lambda: self._ask(key, asked))
                except BaseException:
                    # Not swallowed: raised, once the slot is free, so the next step asks again.
                    self._in_flight.discard(key[2])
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

    def _ask(self, key: _Key, asked: Asked) -> None:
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
                self._in_flight.discard(key[2])


def _backup_key(asked: Asked) -> _Key | None:
    """The key of a backup's, a run's, or a start's ask; None for any other."""
    call = asked.call
    if not isinstance(call, ModuleCall) or type(call.ask) is not str:
        return None
    body = object_from(call.ask)
    keys = frozenset(body or ())
    if keys not in (backup_call.ASK_KEYS, migrate_call.ASK_KEYS, START_KEYS):
        return None
    return asked.work, call.ask, keys == START_KEYS
