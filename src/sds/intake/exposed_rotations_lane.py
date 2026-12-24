"""The lane that tells the Warden of each exposed secret SDS is rotating, from the report until the
rotation ends with the new value in use (rules 21 and 24).

On each run, each open rotation that's for an exposure (`sds.intake.rotation`) gives a report, which
the runner raises, with why it isn't acting: it's stopped or stuck, the Warden's stop holds it, or
it waits for another rotation of its secret (`sds.orchestrator.beside_a_rotation`). It adds nothing
to the record and starts nothing, so it runs whatever the stop says: an exposed secret is as exposed
while SDS is stopped (rule 35). The client sees the same work in Change Manager, from the record.

One that ended with the new value in use gives a report that it's over, which resolves its alert.
That's read from the record, and given once by each process, so an alert raised before a restart is
resolved after it. One that ended any other way, such as by the Warden's close, gives none: the
exposed value may still work, so its alert stays open until a person closes it.

A rotation that can't be read, but whose first entry says it's for an exposure, may be open, so it's
reported too, and never as over.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from sds.identity_and_secrets.rotation_record import switched_at
from sds.intake.rotation import names_a_rotation
from sds.orchestrator.beside_a_rotation import why_a_rotation_waits
from sds.orchestrator.entries import Entry, SecretToRotate, WhyRotate
from sds.orchestrator.place import rotation_of, where_it_stands
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.member_entries import MemberName
from sds.record.work_list import Gist, UnreadWork, WorkList


@dataclass(frozen=True)
class ExposedRotationReport:
    """An open rotation of the exposed `secret`, and why it isn't acting, empty when it may; or one
    that's `over`, with the new value in use."""

    secret: str
    work: str
    waits: str = ""
    over: bool = False


@dataclass(frozen=True)
class _Exposed:
    """A rotation for an exposure. `is_open` until it's finished, closed, or cancelled.
    `new_value_in_use` says it finished, neither closed, cancelled, nor stopped, and the module
    itself answered its switch done."""

    opened: SecretToRotate
    is_open: bool
    new_value_in_use: bool


def _exposed(work: str, entries: Sequence[Entry]) -> _Exposed | None:
    opened = rotation_of(work, entries)
    if opened is None or opened.why is not WhyRotate.EXPOSED:
        return None
    place = where_it_stands(work, entries)
    if place is None:
        return _Exposed(opened, is_open=True, new_value_in_use=False)
    ended = place.ended is not None
    whole = place.finished and not ended and place.stopped is None
    return _Exposed(
        opened,
        is_open=not (place.finished or ended),
        new_value_in_use=whole and switched_at(work, entries) is not None,
    )


EXPOSED_ROTATION: Final = Gist("a rotation for an exposure, and how it ended", _exposed)


@dataclass
class ExposedRotationsLane:
    """`looked` holds None once a run has read every rotation. `_said_over` holds the works this
    process has said are over."""

    works: WorkList
    stop: WardensStop
    looked: set[MemberName | None] = field(default_factory=set, init=False)
    _said_over: set[str] = field(default_factory=set, init=False)

    def report(self, now: datetime) -> tuple[ExposedRotationReport, ...]:
        self.looked = set()
        found: list[ExposedRotationReport] = []
        for work, its in self.works.gists(EXPOSED_ROTATION, names_a_rotation).items():
            report = None if its is None else self._report(work, its)
            if report is not None:
                found.append(report)
        # Only now, since a run that raises gives no report.
        self._said_over |= {each.work for each in found if each.over}
        self.looked.add(None)
        return tuple(found)

    def _report(self, work: str, its: _Exposed | UnreadWork) -> ExposedRotationReport | None:
        if isinstance(its, UnreadWork):
            opened = its.opening
            if not isinstance(opened, SecretToRotate) or opened.why is not WhyRotate.EXPOSED:
                return None
            return ExposedRotationReport(opened.secret, work, "its record can't be read")
        secret = its.opened.secret
        if its.is_open:
            waits = why_it_isnt_acting(work, self.works.entries(work), self.works, self.stop)
            return ExposedRotationReport(secret, work, waits)
        if its.new_value_in_use and work not in self._said_over:
            return ExposedRotationReport(secret, work, over=True)
        return None


def why_it_isnt_acting(
    work: str, entries: Sequence[Entry], works: WorkList, stop: WardensStop
) -> str:
    """Why an open rotation doesn't act now, each reason there is: its own stop or that it's stuck,
    the Warden's stop, and another rotation of its secret. Empty: nothing holds it."""
    place = where_it_stands(work, entries)
    own = None
    if place is not None and place.stopped is not None:
        own = f"the work stopped at {place.stage.value}, and waits for the Warden"
    elif place is not None and place.stuck is not None:
        own = f"the work is stuck at {place.stage.value}, and waits for the Warden"
    stopped = read_stop(stop, Stage.INTAKE)
    held = stopped.reason if stopped.switch is not Switch.CLEAR else None
    return "; ".join(why for why in (own, held, why_a_rotation_waits(work, entries, works)) if why)
