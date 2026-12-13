"""The health station, made with a made-up module actor over the health tests' fake app, and the
calls a test asks it. Nothing here is real."""

import pytest
from sds.modules.health.station import HealthStation

from sds.modules.health.call import MODULE, ask
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, Call, ModuleCall
from sds.orchestrator.stages import Stage
from tests.modules.health.conftest import HOST, PATH, TIMEOUT

ACTOR = Actor(ActorKind.MODULE, "health module")


def asking(call: Call) -> Asked:
    return Asked(work="work-1", stage=Stage.RELEASE, round=1, call=call)


def health_call(host: str = HOST, path: str = PATH) -> Asked:
    return asking(ModuleCall(name="health-before", ask=ask(host, path), module=MODULE))


@pytest.fixture
def station(outbound):
    return HealthStation(ACTOR, outbound, timeout=TIMEOUT)
