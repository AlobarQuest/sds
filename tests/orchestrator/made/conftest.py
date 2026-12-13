"""A stage stand-in at Make that calls a module, then gives back `MADE` naming that reply, and then
done. Make's own stage isn't built yet, so its calls and returns are scripted here."""

from typing import Any

from sds.make.candidate import Candidate
from sds.orchestrator.calls import Call, ModelCall, ModuleCall
from sds.orchestrator.entries import Made, Outcome
from sds.orchestrator.stage_contract import Making, Returned
from sds.orchestrator.stages import Stage

WRITE = "the round's write"
CANDIDATE = Candidate(commit="1" * 40, base="2" * 40)
MODULE_CALL = ModuleCall(name=WRITE, ask="write the round's commit", module="module-1")
MODEL_CALL = ModelCall(name=WRITE, ask="write the round's commit")


def made(reply: Any = WRITE, candidate: Any = CANDIDATE, **more):
    making = Making(reply, candidate)
    return Returned(Outcome.MADE, "the round's commit is made", made=making, **more)


def calls_then_makes(flow, call: Call = MODULE_CALL, returned=None):
    """Script Make: call once, give back `returned` (made, naming the call's reply) once the reply
    is in the record, and done once a `Made` is."""

    def script(given):
        if any(isinstance(entry, Made) for entry in given.entries):
            return Returned(Outcome.DONE, "Make was done")
        if any(reply.name == call.name for reply in given.replies()):
            return returned or made(call.name)
        return Returned(Outcome.CALL, "a station is called", call=call)

    flow.stages[Stage.MAKE].script = script
