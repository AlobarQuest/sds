"""How a read Watch and report waits on goes on past the stage's time limit, and the one home of
that rule (rule 21).

`read_again` asks for the running commit until the app reports the merged one, however long that
takes. Within the time limit, each read waits its pause (`read_pause`), and each reply is recorded.
Past it, the Warden has been alerted, so `SlowerReads` reads only once every `SLOWER_READ_EVERY`,
and a reply that's the same as the last one recorded, the same outcome and the same commit, is
logged and given as no reply yet: the call stays out, and the record gets nothing. Any other reply
is given, so it's recorded and the stage acts on it, and the merged commit finishes the work.

The slower reads fall at whole intervals after the last recorded reply, which the record holds. An
instance that restarts can't know whether the interval it's in had its read, so it waits for the
next one: a restart never reads early.

The Warden's retry starts the time limit again, and the first read after it is made at once, with
no pause.

The rollback's own reads (`app_back`, `revert`) end at the time limit, where the work is stuck, so
none of them waits past it, and a reply to one that's still out then is given as it is.
"""

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Final

import structlog

from sds.instance.kinds import WholeNumber
from sds.orchestrator.calls import Asked, Reply
from sds.orchestrator.entries import Entry, Replied, Retried
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Station
from sds.orchestrator.this_round import try_of
from sds.orchestrator.waiting import past_its_limit
from sds.watch_and_report.read_again import READ

LOG = structlog.get_logger(__name__)

SLOWER_READ_EVERY: Final = WholeNumber(
    name="slower_read_every",
    meaning=(
        "The seconds between two reads of the commit an app runs, for work waiting at Watch and"
        " report past its time limit."
    ),
    lowest=60,
    highest=24 * 60 * 60,
    zero_allowed=False,
    default=15 * 60,
)


class SlowerReads:
    """`station` reads at once, and `paused` is the same station with its pause. `limits` and
    `record` say whether the work is past its limit, and `clock` gives the time, with a zone."""

    def __init__(
        self,
        station: Station,
        paused: Station,
        *,
        every: timedelta,
        limits: TimeLimits,
        record: Record,
        clock: Callable[[], datetime],
    ) -> None:
        self._station = station
        self._paused = paused
        self._every = every
        self._limits = limits
        self._record = record
        self._clock = clock
        # For each work and round, the call out, and the last interval it was read or first seen in.
        self._seen: dict[tuple[str, int], tuple[str, int]] = {}

    def call(self, asking: Asked, /) -> Reply | None:
        if asking.stage is not Stage.WATCH_AND_REPORT:
            return self._paused.call(asking)
        entries = self._record.entries(asking.work)
        if _first_after_a_retry(entries, asking):
            return self._station.call(asking)
        last = _last_reply(entries, asking)
        now = self._clock()
        if last is None or not self._past_its_limit(asking.work, entries, now):
            return self._paused.call(asking)
        return self._slower(asking, last, now)

    def _past_its_limit(self, work: str, entries: Sequence[Entry], now: datetime) -> bool:
        place = where_it_stands(work, entries)
        return place is not None and past_its_limit(self._limits, place, now) is not None

    def _slower(self, asking: Asked, last: Replied, now: datetime) -> Reply | None:
        key, name = (asking.work, asking.round), asking.call.name
        interval = (now - last.at) // self._every
        seen_name, seen = self._seen.get(key, (None, 0))
        if seen_name == name and interval <= seen:
            return None
        self._seen[key] = (name, interval)
        if seen_name != name:
            return None
        reply = self._station.call(asking)
        if reply == last.reply:
            LOG.info("a waiting read gave the same answer again", work=asking.work)
            return None
        return reply


def _here(entries: Sequence[Entry], asking: Asked) -> list[Entry]:
    return [
        entry for entry in entries if (entry.stage, entry.round) == (asking.stage, asking.round)
    ]


def _first_after_a_retry(entries: Sequence[Entry], asking: Asked) -> bool:
    """Whether the Warden retried the work here, and nothing has replied here since."""
    acts = [entry for entry in _here(entries, asking) if isinstance(entry, Retried | Replied)]
    return bool(acts) and isinstance(acts[-1], Retried)


def _last_reply(entries: Sequence[Entry], asking: Asked) -> Replied | None:
    """The last recorded reply to the read that waits past the limit, when `asking` is one of its
    tries; None for any other call, or before its first reply."""
    if try_of(asking.call.name, READ) is None:
        return None
    replies = [
        entry
        for entry in _here(entries, asking)
        if isinstance(entry, Replied) and try_of(entry.call_name, READ) is not None
    ]
    return replies[-1] if replies else None
