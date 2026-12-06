"""Work that's stuck at Release, in the alarm's small record. The reply's words are made up, and no
test finds them in an alert."""

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import Called, Replied, Stuck
from sds.orchestrator.stages import Stage
from tests.instance.conftest import INSTANCE, START

MODULE = Actor(ActorKind.MODULE, "module-1")
REFUSAL = "words-from-the-refusal"
STUCK = Step(StepKind.STUCK, "the step's own reason, which the alert doesn't use")


def stuck(record, work, call_name="merge", at=START):
    """Add the arrival at Release, the merge's call, its reply, and the stuck entry."""
    record.arrived(work, Stage.RELEASE, at)
    place = {"work": work, "stage": Stage.RELEASE, "round": 1, "at": at}
    call = ModuleCall(name=call_name, ask="merge the candidate", module="module-1")
    record.add(Called(**place, by=INSTANCE, call=call))
    reply = Reply(MODULE, REFUSAL)
    record.add(Replied(**place, by=MODULE, call_name=call_name, reply=reply))
    record.add(Stuck(**place, by=INSTANCE, call_name=call_name))
