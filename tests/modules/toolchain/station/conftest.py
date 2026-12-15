"""The toolchain station over the GitHub tests' fake GitHub, with the GitHub station's stand-in for
the landlord caller's tokens, and the calls a test asks it. Nothing here is real."""

import pytest

from sds.modules.github.repository_token import RepositoryToken
from sds.modules.toolchain.spec_form_call import MODULE, ask
from sds.modules.toolchain.station import ToolchainStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, Call, ModuleCall
from sds.orchestrator.stages import Stage
from tests.modules.github.conftest import TIMEOUT, github, outbound, repository, waits
from tests.modules.github.station.conftest import MEMBER, NOW, RESOURCE, StandInTokens
from tests.modules.toolchain.conftest import NAME

__all__ = ["github", "outbound", "repository", "waits"]

ACTOR = Actor(ActorKind.MODULE, "toolchain module")
COMMIT = "a" * 40


def asking(call: Call) -> Asked:
    return Asked(work="work-1", stage=Stage.MAKE, round=1, call=call)


def spec_form_call(name: str = NAME, commit: str = COMMIT) -> Asked:
    return asking(ModuleCall(name="spec-form", ask=ask(name, commit), module=MODULE))


@pytest.fixture
def tokens():
    return StandInTokens()


@pytest.fixture
def the_repository(repository, tokens):
    return RepositoryToken(MEMBER, repository, RESOURCE, tokens, clock=lambda: NOW)


@pytest.fixture
def station(outbound, the_repository):
    return ToolchainStation(ACTOR, outbound, the_repository, timeout=TIMEOUT)
