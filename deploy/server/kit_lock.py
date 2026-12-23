"""A lock file, held by one process at a time. The kit and the put-back pass share `LOCK`, so the
two never act at once on a server, whatever settings file each is given."""

import fcntl
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

LOCK: Final = Path("/run/lock/sds-kit.lock")
LOOK_EVERY: Final = 0.5


class Busy(Exception):
    """Another process still held the lock once the wait was over."""


@contextmanager
def held(path: Path, wait: float = 0.0) -> Iterator[None]:
    """Holds the lock at `path`, waiting at most `wait` seconds for it, or raises `Busy`."""
    end = time.monotonic() + wait
    with path.open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                # Not swallowed: it's looked at again until the wait is over, and then raised.
                if time.monotonic() >= end:
                    raise Busy from None
            time.sleep(LOOK_EVERY)
        yield
