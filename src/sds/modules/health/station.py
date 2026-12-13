"""The health module's station: what a module call to the health module reaches (D-154; rules 11,
23, 25).

The wiring builds it with the module's actor, the outbound guard, and a timeout, all passed in, and
keys it by `MODULE`. Each call to the health module reads the host and path its ask names (rule
25) with a `HealthReader` built for that address, once, and replies as the module with the reply
`call` writes, which never repeats the app's text. Any other call, or an ask of another shape, is
refused with `ValueError` before anything is sent, in words that don't repeat the ask.

A read acts on nothing, so its reply names nothing acted on or deleted, and the same call again is
a fresh read, which may answer otherwise: the record keeps the first reply it took for the call,
and the station holds no memory. It always replies, since a read always has its answer.
"""

from sds.identity_and_secrets.outbound import Outbound, seconds
from sds.modules.health.call import MODULE, asked, reply
from sds.modules.health.reader import HealthReader
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply


class HealthStation:
    def __init__(self, actor: Actor, outbound: Outbound, *, timeout: float) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODULE:
            raise ValueError("the health station replies as a module")
        self._actor = actor
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def call(self, asking: Asked, /) -> Reply:
        """Read the app at the asked host and path once, and reply with the answer."""
        call = asking.call
        if not isinstance(call, ModuleCall) or call.module != MODULE:
            raise ValueError("the health station takes only a call to the health module")
        host, path = asked(call.ask)
        answer = HealthReader(host, path, self._outbound, timeout=self._timeout).read()
        return Reply(by=self._actor, data=reply(host, path, answer))
