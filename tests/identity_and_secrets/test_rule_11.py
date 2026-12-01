"""Rule 11, this area's part: a machine caller is named as the one actor its credential stands for.

An unknown credential, an empty one, or one that names no actor gives no actor at all.
"""

import pytest

from sds.identity_and_secrets.machine_callers import (
    MachineCallers,
    MachineCredential,
    NotAMachineCaller,
)
from sds.identity_and_secrets.values import fingerprint_of


def test_rule_11_a_known_credential_names_its_actor(held, other_held, instance_actor, module_actor):
    callers = MachineCallers(
        [
            MachineCredential(held.fingerprint, instance_actor),
            MachineCredential(other_held.fingerprint, module_actor),
        ]
    )
    assert callers.actor_for(held.reveal()) == instance_actor
    assert callers.actor_for(other_held.reveal()) == module_actor


@pytest.mark.parametrize("presented", ["made-up-but-not-listed", "", "   ", None, b"bytes", 1])
def test_rule_11_an_unknown_or_empty_credential_gives_no_actor(held, instance_actor, presented):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    with pytest.raises(NotAMachineCaller):
        callers.actor_for(presented)


def test_rule_11_no_list_gives_no_actor(held):
    with pytest.raises(NotAMachineCaller):
        MachineCallers([]).actor_for(held.reveal())


@pytest.mark.parametrize("actor", [None, "instance-a", ""])
def test_rule_11_a_credential_that_names_no_actor_is_refused(held, actor):
    with pytest.raises(ValueError, match="actor"):
        MachineCredential(held.fingerprint, actor)


def test_rule_11_a_fingerprint_that_names_two_actors_is_refused(held, instance_actor, module_actor):
    with pytest.raises(ValueError, match="one actor"):
        MachineCallers(
            [
                MachineCredential(held.fingerprint, instance_actor),
                MachineCredential(fingerprint_of(held.reveal()), module_actor),
            ]
        )
