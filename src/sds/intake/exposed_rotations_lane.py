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
from sds.intake.rotation import is_open, names_a_rotation
from sds.orchestrator.beside_a_rotation import why_a_rotation_waits
from sds.orchestrator.entries import Entry, SecretToRotate, WhyRotate
from sds.orchestrator.place import rotation_of, where_it_stands
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.work_list import UnreadWork, WorkList, read_work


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
        for work in sorted(self.works.works()):
            if names_a_rotation(work):
                entries = read_work(self.works, work)
                anyones = anyones or (isinstance(entries, UnreadWork) and entries.is_anyones)
                found.extend(self._report(work, entries))
        told = {each.secret for each in found}
        none = [ExposedRotationReport(each) for each in ROTATED if each not in told]
        return (*found, *(() if anyones else none))

    def _report(
        self, work: str, entries: tuple[Entry, ...] | UnreadWork
    ) -> tuple[ExposedRotationReport, ...]:
        if isinstance(entries, UnreadWork):
            rotation = entries.opening
            if not isinstance(rotation, SecretToRotate) or rotation.why is not WhyRotate.EXPOSED:
                return ()
            return (ExposedRotationReport(rotation.secret, work, "its record can't be read"),)
        rotation = rotation_of(work, entries)
        if rotation is None or rotation.why is not WhyRotate.EXPOSED or not is_open(work, entries):
            return ()
        waits = why_it_isnt_acting(work, entries, self.works, self.stop)
        return (ExposedRotationReport(rotation.secret, work, waits),)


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
