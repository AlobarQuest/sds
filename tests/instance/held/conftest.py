"""Work held at Watch and report, in the alarm's small record."""

from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import Held
from sds.orchestrator.stages import Stage
from tests.instance.conftest import INSTANCE, START

REVERT = "7" * 40
HELD = Step(StepKind.CHANGE_HELD, "the step's own reason, which the alert doesn't use")


def held(record, work, at=START):
    """Add the arrival at Watch and report and the held entry."""
    record.arrived(work, Stage.WATCH_AND_REPORT, at)
    place = {"work": work, "stage": Stage.WATCH_AND_REPORT, "round": 1, "at": at}
    record.add(Held(**place, by=INSTANCE, commit=REVERT))
