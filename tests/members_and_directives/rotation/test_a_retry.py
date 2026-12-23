"""The Warden's retry of a rotation at Release goes on from the old value's copy the round already
kept: it keeps no second one, and never takes the new value for the old one, wherever the store
holds the two."""

import pytest

from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL_KEPT as KEPT
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.stages import Stage
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, SECRET


def test_a_retry_with_the_new_value_in_both_finishes_from_the_copy(exposed, retried):
    vault = exposed.world.vault
    exposed.step_until(lambda: exposed.asked_for(Step.SWITCH))
    # The process stopped between the swap's two writes, and the store took no write after it.
    exposed.world.change_manager.place("made-up", "made-up", NEW)
    vault.main[SECRET] = NEW
    vault.fail.add("write temporary")
    with pytest.raises(StageRaisedError):
        exposed.run()
    [kept] = [each for each, (_, name, _) in vault.temporaries.items() if name == KEPT]
    vault.fail.clear()
    retried(exposed)
    creates = vault.asked.count("create")

    exposed.step_until(lambda: exposed.stands.stage is not Stage.RELEASE)

    assert vault.asked.count("create") == creates
    assert vault.temporaries[kept] == (exposed.work, KEPT, OLD)
    assert exposed.run().kind is StepKind.FINISHED
    assert exposed.world.change_manager.placed == vault.main[SECRET] == NEW
    assert vault.temporaries == {}


def test_a_secret_changed_since_the_old_value_was_kept_is_stuck_and_left_as_it_is(exposed):
    world, changed = exposed.world, SecretValue("made-up-value-of-neither")
    exposed.step_until(lambda: exposed.asked_for(Step.SWITCH))
    world.vault.main[SECRET] = changed

    assert exposed.run().kind is StepKind.STUCK

    assert world.vault.main[SECRET] == changed
    assert world.change_manager.placed == OLD
