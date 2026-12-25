"""How long work may wait at each stage. Every stage has a limit, and there's no default. Its values
are the instance's settings, declared in `sds.orchestrator.limit_settings`."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from sds.orchestrator.entries import check_time
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage


@dataclass(frozen=True)
class PastLimit:
    """The work has waited at the stage for longer than its limit. It's an alert. `since` is when
    the limit counted from: the arrival, or the Warden's last retry that counts (D-135).
    `past_since_the_close` is whether it's also that long since the Warden closed the work at this
    stage and round, or they didn't close it there: until then, a close may be that one, sent again
    (`sds.orchestrator.closing`)."""

    work: str
    stage: Stage
    since: datetime
    limit: timedelta
    past_since_the_close: bool = True


class TimeLimits:
    def __init__(self, limits: Mapping[Stage, timedelta]) -> None:
        for stage in limits:
            if not isinstance(stage, Stage):
                raise ValueError(f"a limit for something that isn't a stage: {stage!r}")
        for stage in Stage:
            limit = limits.get(stage)
            if not isinstance(limit, timedelta) or limit <= timedelta(0):
                raise ValueError(f"{stage.value} has no usable time limit: {limit!r}")
        self._limits = dict(limits)

    def of(self, stage: Stage) -> timedelta:
        return self._limits[stage]

    def past(self, place: Place, now: datetime) -> PastLimit | None:
        """None while the wait is within the limit, or when the work is finished, or cancelled or
        closed and not at Watch and report, or closed a second time, which ends it where it stands
        (D-153). Work cancelled or closed at Make or later moves to
        Watch and report, where its limit counts as any work's does, so a delete that couldn't check
        alerts (rule 21).

        The limit counts from `place.limit_counts_from`, so a time between the arrival and a later
        retry is within it. Stopped work isn't finished, so it's still past its limit. A time before
        the arrival raises, and so does a place with no time its limit counts from, for work still
        waiting: it can't be answered, and None means that all is well.
        """
        check_time(now)
        if now < place.arrived_at:
            raise ValueError(f"{now} is before {place.work} arrived at {place.stage.value}")
        if (
            place.finished
            or place.closed_again is not None
            or (place.ended is not None and place.stage is not Stage.WATCH_AND_REPORT)
        ):
            return None
        since = place.limit_counts_from
        if since is None:
            raise ValueError(f"{place.work}'s place doesn't say when its limit counts from")
        limit = self.of(place.stage)
        if now - since <= limit:
            return None
        closed = place.closed
        closed_here = closed is not None and (closed.stage, closed.round) == (
            place.stage,
            place.round,
        )
        since_the_close = closed is None or not closed_here or now - closed.at > limit
        return PastLimit(place.work, place.stage, since, limit, since_the_close)
