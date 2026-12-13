"""The running-commit station, made with a made-up module actor over the running-commit tests'
fake app, and the calls a test asks it. Nothing here is real."""

import pytest

from sds.modules.running_commit.call import MODULE, ask
from sds.modules.running_commit.station import RunningCommitStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, Call, ModuleCall
from sds.orchestrator.stages import Stage
from tests.modules.running_commit.conftest import HOST, PATH, TIMEOUT

ACTOR = Actor(ActorKind.MODULE, "running-commit module")


def asking(call: Call) -> Asked:
    return Asked(work="work-1", stage=Stage.RELEASE, round=1, call=call)


def running_commit_call(host: str = HOST, path: str = PATH) -> Asked:
    return asking(ModuleCall(name="running-commit", ask=ask(host, path), module=MODULE))


@pytest.fixture
def station(outbound):
    return RunningCommitStation(ACTOR, outbound, timeout=TIMEOUT)
