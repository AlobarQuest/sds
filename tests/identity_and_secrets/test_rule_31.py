"""Rule 31, this area's part: a machine caller is identified as a machine's, never as a person's.

A person's identity is Change Manager's; here, a person's kind can't be listed as a machine caller.
"""

import pytest

from sds.identity_and_secrets.machine_callers import MachineCallers, MachineCredential
from sds.identity_and_secrets.values import fingerprint_of
from sds.orchestrator.actors import Actor, ActorKind

MACHINE_CALLERS = [ActorKind.INSTANCE, ActorKind.MODULE]


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind not in MACHINE_CALLERS])
def test_rule_31_only_an_instance_or_a_module_is_a_machine_caller(held, kind):
    with pytest.raises(ValueError, match="machine caller"):
        MachineCredential(held.fingerprint, Actor(kind, "someone"))


@pytest.mark.parametrize("kind", MACHINE_CALLERS)
def test_rule_31_an_instance_and_a_module_are_machine_callers(held, kind):
    actor = Actor(kind, "something")
    callers = MachineCallers([MachineCredential(held.fingerprint, actor)])
    assert callers.actor_for(held.reveal()).kind is kind


@pytest.mark.parametrize(
    "listed",
    [[(fingerprint_of("made-up-value"), Actor(kind, "someone"))] for kind in ActorKind],
)
def test_rule_31_a_list_holds_only_machine_credentials(listed):
    with pytest.raises(ValueError, match="machine credentials"):
        MachineCallers(listed)
