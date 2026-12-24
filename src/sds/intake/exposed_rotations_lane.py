"""The lane that tells the Warden of each exposed secret SDS is rotating, from the report until the
rotation ends (rules 21 and 24).

On each run, each open rotation that's for an exposure (`sds.intake.rotation`) gives a report, which
the runner raises, with why it isn't acting: it's stopped or stuck, the Warden's stop holds it, or
it waits for another rotation of its secret (`sds.orchestrator.beside_a_rotation`). A secret with
none gives a report that says so, so its alert closes. It adds nothing to the record and starts
nothing, so it runs whatever the stop says: an exposed secret is as exposed while SDS is stopped
(rule 35). The client sees the same work in Change Manager, from the record.

A rotation that can't be read, but whose first entry says it's for an exposure, may be open, so it's
reported too. While the first entry of one can't be read either, it may be any secret's, so no
secret is said to have none.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import ROTATING, Rotating
from sds.intake.rotation import names_a_rotation
from sds.orchestrator.beside_a_rotation import why_a_rotation_waits
from sds.orchestrator.entries import Entry, SecretToRotate, WhyRotate
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.work_list import UnreadWork, WorkList


@dataclass(frozen=True)
class ExposedRotationReport:
    """An open rotation of the exposed `secret`, and why it isn't acting, empty when it may; or no
    `work`, when none is open."""

    secret: str
    work: str | None = None
    waits: str = ""


@dataclass(frozen=True)
class ExposedRotationsLane:
    works: WorkList
    stop: WardensStop

    def report(self, now: datetime) -> tuple[ExposedRotationReport, ...]:
        found: list[ExposedRotationReport] = []
        anyones = False
        for work, its in self.works.gists(ROTATING, names_a_rotation).items():
            anyones = anyones or (isinstance(its, UnreadWork) and its.is_anyones)
            if its is not None:
                found.extend(self._report(work, its))
        told = {each.secret for each in found}
        none = [ExposedRotationReport(each) for each in ROTATED if each not in told]
        return (*found, *(() if anyones else none))

    def _report(self, work: str, its: Rotating | UnreadWork) -> tuple[ExposedRotationReport, ...]:
        opened = its.opening if isinstance(its, UnreadWork) else its.opened
        if not isinstance(opened, SecretToRotate) or opened.why is not WhyRotate.EXPOSED:
            return ()
        if isinstance(its, UnreadWork):
            return (ExposedRotationReport(opened.secret, work, "its record can't be read"),)
        if not its.is_open:
            return ()
        waits = why_it_isnt_acting(work, self.works.entries(work), self.works, self.stop)
        return (ExposedRotationReport(opened.secret, work, waits),)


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
