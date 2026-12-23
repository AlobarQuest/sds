"""A station whose reads each wait a pause before they're read (rule 21).

Each try of a read is its own call, and a module's own couldn't check is asked again, up to
`this_round.TRIES` tries. `PausedReads` answers no reply yet until the pause from when a call was
first asked is over, and only then asks the station. The conveyor takes no reply yet as a wait, so
the runner goes on to the next work, and asks again on a later pass. So each try waits at least the
pause, and a brief outage, or a check still running, can't spend every try at once. Its memory of
when a call was first asked is lost when the instance restarts, and the pause then counts again
from the next ask, which only waits longer.

`pausing` says which calls wait; any other is asked at once. Release's deploy ask isn't a read, but
its later tries wait the same way (`sds.release.deploy_pause`), and so do Make's later asks of a
launch's step still running (`sds.make.step_ask_pause`). Each stage that pauses a read keeps its
pause's setting, and the check that the pause fits its time limit, with itself. One station can have
a pause in front of another, each naming calls the other doesn't.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

from sds.orchestrator.calls import Asked, Reply
from sds.orchestrator.stations import Station


def every_call(asking: Asked, /) -> bool:
    """Every call waits the pause."""
    return True


class PausedReads:
    """`station`, holding back each call `pausing` names until the pause from when it was first
    asked is over. `clock` gives the time, with a zone."""

    def __init__(
        self,
        station: Station,
        *,
        pause: int,
        clock: Callable[[], datetime],
        pausing: Callable[[Asked], bool] = every_call,
    ) -> None:
        self._station = station
        self._pause = timedelta(seconds=pause)
        self._clock = clock
        self._pausing = pausing
        self._first_asked: dict[tuple[str, int, str], datetime] = {}

    def call(self, asking: Asked, /) -> Reply | None:
        """No reply yet while a paused call's pause is on; then the station's reply, once."""
        if not self._pausing(asking):
            return self._station.call(asking)
        key = (asking.work, asking.round, asking.call.name)
        now = self._clock()
        first = self._first_asked.setdefault(key, now)
        if now < first + self._pause:
            return None
        del self._first_asked[key]
        return self._station.call(asking)
