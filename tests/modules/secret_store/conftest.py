"""The secret store station over the real landlord caller, which sends to the identity tests'
stand-in landlord through the real guard, and the calls a test asks it. Nothing here is real.

The stand-in answers each ask as the landlord's contract says, so asking again answers as the
contract does: the same launch for the same start, the one run of a step, and already gone after a
remove.
"""

import pytest

from sds.identity_and_secrets.landlord_launch_run import RunAsk
from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.launch_call import remove_ask
from sds.modules.secret_store.station import SecretStoreStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, Call, ModuleCall
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import work_name
from tests.identity_and_secrets.landlord.conftest import (
    NOW,
    caller,
    landlord,
    landlord_outbound,
    placed,
)
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH

__all__ = ["caller", "landlord", "landlord_outbound", "placed"]

ACTOR = Actor(ActorKind.MODULE, "secret store module")
MEMBER = "example-member"
# The work as SDS names it outside the record, which each ask id is made from.
WORK_NAME = work_name("work-1", NOW)
RUN = RunAsk(launch=LAUNCH, step=1, command=("npm", "install", "left-pad@1.3.1"), time_limit_s=600)


def asking(call: Call) -> Asked:
    return Asked(work="work-1", stage=Stage.MAKE, round=1, call=call)


def secret_store_call(
    ask: str, *, may_act_on: tuple[str, ...] = (MEMBER,), may_delete: tuple[str, ...] = ()
) -> Asked:
    """A call to the secret store module with `ask`, which may act on the member by default."""
    return asking(
        ModuleCall(
            name="secret-store-1",
            ask=ask,
            module=MODULE,
            may_act_on=may_act_on,
            may_delete=may_delete,
        )
    )


def removing(launch: str = LAUNCH) -> Asked:
    """The remove's call, which names the launch as what it acts on and deletes."""
    return secret_store_call(remove_ask(launch), may_act_on=(MEMBER, launch), may_delete=(launch,))


@pytest.fixture
def station(caller):
    return SecretStoreStation(ACTOR, caller, clock=lambda: NOW)
