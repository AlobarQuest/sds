"""Work the Warden closed, or the client cancelled, at Make or later, on the conveyor with Watch and
report's own stage joined (D-148, D-150).

`ended_at` takes `Watching`'s work to a stage, before that stage runs, and adds the close or the
cancel there. Each `ENDINGS` entry is how the work ends and the reason its later lines say, written
out here so a test doesn't read it from the code it checks.
"""

from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Cancelled, Closed, StageLine
from sds.orchestrator.stages import ORDER, Stage
from tests.orchestrator.watch_and_report.conftest import Watching

WARDEN = Actor(ActorKind.WARDEN, "a-warden-the-area-makes-up")


def close_at(flow, stage):
    flow.record.add(
        Closed(work=flow.work, stage=stage, round=flow.visits()[-1][1], by=WARDEN, at=flow.now)
    )


def cancel_at(flow, stage):
    flow.record.add(
        Cancelled(
            work=flow.work, stage=stage, round=flow.visits()[-1][1], by=flow.client, at=flow.now
        )
    )


ENDINGS = {
    "closed": (close_at, "nothing was needed, because the Warden closed the work"),
    "cancelled": (cancel_at, "nothing was needed, because the client cancelled the work"),
}
# A cancel comes before Release starts, so cancelled work stands at Make or Verify.
ENDED_AT = [
    (Stage.MAKE, "closed"),
    (Stage.VERIFY, "closed"),
    (Stage.RELEASE, "closed"),
    (Stage.MAKE, "cancelled"),
    (Stage.VERIFY, "cancelled"),
]
ENDED_AT_IDS = [f"{how} at {stage.value}" for stage, how in ENDED_AT]


def ended_at(stage, how, watching=None):
    """`watching`'s work, or a new one's, ended `how` at `stage`, before `stage` runs."""
    watching = Watching() if watching is None else watching
    watching.run_to(stage)
    end, _ = ENDINGS[how]
    end(watching.flow, stage)
    return watching


def after(stage):
    """The stages strictly after `stage` and before Watch and report."""
    return ORDER[ORDER.index(stage) + 1 : ORDER.index(Stage.WATCH_AND_REPORT)]


def lines_at(flow, stage):
    return [line for line in flow.of(StageLine) if line.stage is stage]


def deleted(flow, round=1):
    return f"the round branch {round_branch(flow.work_name(), round)} was deleted"
