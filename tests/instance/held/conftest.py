"""Work held at Watch and report, in the alarm's small record."""

from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import Held, Moved
from sds.orchestrator.stages import Stage
from tests.instance.conftest import INSTANCE, START

BEFORE = "7" * 40
HELD = Step(StepKind.CHANGE_HELD, "the step's own reason, which the alert doesn't use")


def held(record, work, at=START, round=1, commit: str | None = BEFORE):
    """Add the arrival at Watch and report and the held entry, in `round`, naming `commit`, the
    commit the app is back on, or None for a hold with nothing rolled back."""
    place = {"work": work, "stage": Stage.WATCH_AND_REPORT, "round": round, "at": at}
    record.add(Moved(**place, by=INSTANCE))
    record.add(Held(**place, by=INSTANCE, commit=commit))
