"""The model loop module's station: its read of how a model's attempt ended (rules 11, 22, 30).

A stage never reads a model's reply, so Make asks this module to read the model call's reply, which
the call passes on. The station reads it strictly (`attempt.read_ended`) and replies, as the module,
with the same words. A model's reply it can't read ended the attempt as malformed (rule 30), so the
station replies that, and never couldn't check. It acts on nothing, so the same call again is the
same read. Any other call is refused with `ValueError`, in words that don't repeat the ask.
"""

from sds.make.attempt import MODULE, READ_ASK, Ended, ended_reply, read_ended
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply


class AttemptReadStation:
    def __init__(self, actor: Actor) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODULE:
            raise ValueError("the model loop's read replies as a module")
        self._actor = actor

    def call(self, asking: Asked, /) -> Reply:
        call = asking.call
        if not isinstance(call, ModuleCall) or call.module != MODULE or call.ask != READ_ASK:
            raise ValueError("the model loop's station takes only its read of an attempt")
        if call.may_act_on or call.may_delete:
            raise ValueError("the model loop's read acts on nothing")
        if len(asking.passed) != 1:
            raise ValueError("the model loop's read passes on one model's reply")
        ended = read_ended(asking.passed[0])
        return Reply(self._actor, ended_reply(Ended.MALFORMED if ended is None else ended))
