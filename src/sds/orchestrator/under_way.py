"""Whether a work is acting on its member's app now: the one meaning of a deploy, a rollback, or a
restart that's under way (house rule 4; rule 21).

SDS has asked for it and still waits on its outcome, and only for a bounded time:

- At Release, a deploy or a restart acts from the work's first ask there, since every ask of
  Release's leads to the app without a stop, until Release has its line.
- At Watch and report, a rollback acts from its first ask until the app is back, which is when the
  work is held.
- The Warden's retry asks afresh, so what counts is the first ask after the last one.
- Past the time limit of the stage that asked, counted from that ask, it isn't acting any more.

Stuck, stopped, or held work isn't acting, and nor is work that only waits, since it has asked
nothing. Work cancelled or closed acts only while such an ask of it has no reply. A backup never
touches the app, and work that names no member acts on none.

House rule 4's lane (`sds.intake.restart_lane`) starts no restart of an app beside work that's
acting on it, and the conveyor makes work wait beside it (`sds.orchestrator.beside_a_restart`).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sds.orchestrator.entries import Called, Entry, Retried
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import Place, backup_of, first_entry, unanswered, where_it_stands
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import is_the_rollbacks


@dataclass(frozen=True)
class Asks:
    """The first ask, at `at`, of what a work asked of its member's app at `stage` and still waits
    on. It says nothing of the time since."""

    stage: Stage
    at: datetime

    def acts(self, limits: TimeLimits, now: datetime) -> bool:
        """Whether the work is acting on the app at `now`."""
        return now - self.at <= limits.of(self.stage)


def is_acting(work: str, entries: Sequence[Entry], limits: TimeLimits, now: datetime) -> bool:
    """Whether the work, whose entries these are, is acting on its member's app at `now`."""
    asks = asks_of(work, entries)
    return asks is not None and asks.acts(limits, now)


def asks_of(work: str, entries: Sequence[Entry]) -> Asks | None:
    """What the work asked of the app and waits on, or None when it waits on nothing."""
    place = where_it_stands(work, entries)
    if place is None or _is_settled(place):
        return None
    if first_entry(work, entries) is None or backup_of(work, entries) is not None:
        return None
    asks = asks_on_the_app(place, entries)
    if place.ended is not None:
        out = unanswered(entries, place.stage, place.round)
        asks = tuple(ask for ask in asks if ask in out)
    return Asks(place.stage, asks[0].at) if asks else None


def asks_on_the_app(place: Place, entries: Sequence[Entry]) -> tuple[Called, ...]:
    """The asks of a deploy, a rollback, or a restart where the work stands, since the Warden's last
    retry there, in order."""
    asks: list[Called] = []
    for entry in entries:
        if (entry.stage, entry.round) != (place.stage, place.round):
            continue
        if isinstance(entry, Retried):
            asks.clear()
        elif isinstance(entry, Called) and _is_on_the_app(entry):
            asks.append(entry)
    return tuple(asks)


def _is_on_the_app(called: Called) -> bool:
    if called.stage is Stage.WATCH_AND_REPORT:
        return is_the_rollbacks(called.name)
    return called.stage is Stage.RELEASE


def _is_settled(place: Place) -> bool:
    here = (place.line, place.stuck, place.stopped, place.held)
    return any(entry is not None for entry in here)
