"""What the person who reads a work may do to it now, read from where it stands, so that a page
shows the form of an act only where the act has an effect.

Each act's own judge says so, the one its path asks again when the act arrives, whatever a page
showed: the client's cancel (`sds.orchestrator.cancelling`), and the Warden's close
(`sds.orchestrator.closing`), retry (`sds.orchestrator.retrying`), and lift of a hold
(`sds.orchestrator.lift_the_hold`). An act whose judge couldn't check isn't among them.
"""

from collections.abc import Callable, Sequence
from datetime import datetime

from sds.instance.web.wire import CANCEL, CLOSE, LIFT, RETRY
from sds.orchestrator.cancelling import refusal_to_cancel
from sds.orchestrator.closing import refusal_to_close
from sds.orchestrator.entries import Entry
from sds.orchestrator.lift_the_hold import refusal_to_lift
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import Place
from sds.orchestrator.retrying import refusal_to_retry
from sds.orchestrator.waiting import LimitsAt

# The acts' names, of `wire`'s, for a work at a place and its entries.
type MayDo = Callable[[Place, Sequence[Entry]], tuple[str, ...]]


def the_client_may(place: Place, _entries: Sequence[Entry]) -> tuple[str, ...]:
    return (CANCEL,) if refusal_to_cancel(place) is None else ()


class TheWardenMay:
    """The Warden's acts, some of which rest on whether the work is past its time limit by the
    instance's clock, and the retry at Propose on how many tries a draft gets, `draft_tries`."""

    def __init__(
        self, limits: TimeLimits, clock: Callable[[], datetime], *, draft_tries: int
    ) -> None:
        self._limits = limits
        self._draft_tries = draft_tries
        self._clock = clock

    def limits_now(self) -> LimitsAt:
        return LimitsAt(self._limits, self._clock())

    def __call__(self, place: Place, entries: Sequence[Entry]) -> tuple[str, ...]:
        late = self.limits_now().past(place)
        refusals = {
            CLOSE: refusal_to_close(place, late),
            RETRY: refusal_to_retry(place, late, entries, self._draft_tries),
            LIFT: refusal_to_lift(place, place.round, entries),
        }
        return tuple(act for act, refusal in refusals.items() if refusal is None)
