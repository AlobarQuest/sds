"""Whose turn it is to place Change Manager's credential: a rotation's switch, or a put-back
(`put_back`). One of the two acts at a time, so a rotation that starts while the older value is
being put back never ends with that value placed.

`PlacingTurn` is the turn, and nobody waits for it: whoever finds it taken does nothing now, and is
asked again. A put-back holds it from before it reads the record until its last check. The record
holds a switch's ask before the switch is asked for, so a put-back that has the turn and finds no
ask is done before any switch begins.

A place that got no answer may still be under way at the landlord. So after a put-back's, no switch
takes the turn until `SETTLES` seconds have passed, longer than the landlord can take over one. The
process before this one may have stopped in the middle of a put-back's place, so this process's
first switch waits as long too, from when it's first asked. It can't count from its own start:
a second process is wired while it waits for the first to end (`sds.instance.one_runner`), and the
first may place until then.

`SwitchInTurn` stands in front of the secret store station and gives a rotation's switch no reply
yet while it isn't its turn. The conveyor asks again at a later step, where it reads the Warden's
stop again first (rule 35), and the work's time limit goes on counting (rule 21).
"""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Final

from sds.identity_and_secrets.rotation_record import is_a_switch
from sds.orchestrator.calls import Asked, Reply
from sds.orchestrator.stations import Station

# The landlord asks Docker for the container, twice for its process's user, and to write the file:
# at most 60, 10, 10, and 60 seconds.
SETTLES: Final = 180.0


class PlacingTurn:
    """`now` gives the seconds of a clock that only goes forward; only a test gives another."""

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._lock = threading.Lock()
        # None until this process first asks for a switch, or for a place that gets no answer.
        self._settled_at: float | None = None

    @contextmanager
    def for_a_put_back(self) -> Iterator[bool]:
        """Whether the turn is the put-back's, for as long as the `with` lasts."""
        with self._taken() as taken:
            yield taken

    @contextmanager
    def for_a_switch(self) -> Iterator[bool]:
        """Whether the turn is the switch's, for as long as the `with` lasts."""
        with self._taken() as taken:
            if self._settled_at is None:
                self.unanswered()
            yield taken and self._settled_at is not None and self._now() >= self._settled_at

    def unanswered(self) -> None:
        """A place asked for by now may still be under way."""
        self._settled_at = self._now() + SETTLES

    @contextmanager
    def _taken(self) -> Iterator[bool]:
        taken = self._lock.acquire(blocking=False)
        try:
            yield taken
        finally:
            if taken:
                self._lock.release()


class SwitchInTurn:
    """`station`, asked for a rotation's switch only in its turn."""

    def __init__(self, station: Station, turn: PlacingTurn) -> None:
        self._station = station
        self._turn = turn

    def call(self, asking: Asked, /) -> Reply | None:
        if not is_a_switch(asking.call):
            return self._station.call(asking)
        with self._turn.for_a_switch() as its_turn:
            return self._station.call(asking) if its_turn else None
