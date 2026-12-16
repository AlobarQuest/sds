"""A switch that didn't say whether the old value is back leaves Change Manager perhaps holding the
new value while the secret holds the old: the temporary secret is then its only other copy, so
Watch and report keeps it, even for work that ended."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.rotation_record import switch_left_unsure
from sds.orchestrator.entries import Outcome, SecretToRotate
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.watch_and_report.rotation import watch_a_rotation
from tests.identity_and_secrets.rotation.conftest import OLD


def at_watch(flow, ended):
    entries = tuple(flow.record.entries(flow.work))
    given = Given(flow.work, Stage.WATCH_AND_REPORT, 1, entries, ended=ended)
    rotation = entries[0]
    assert isinstance(rotation, SecretToRotate)
    return watch_a_rotation(given, rotation)


def test_an_old_value_not_put_back_keeps_the_temporary_secret_even_when_the_work_ended(exposed):
    world = exposed.world
    world.change_manager.healthy = Answer.FAILED
    world.change_manager.refuse.add(OLD.reveal())
    exposed.run()

    returned = at_watch(exposed, ended=True)

    assert switch_left_unsure(exposed.work, exposed.record.entries(exposed.work))
    assert returned.outcome is Outcome.DONE
    assert "is kept, not deleted" in returned.line
    assert returned.call is None
    assert world.vault.temporaries != {}


@pytest.mark.parametrize("healthy", [Answer.PASSED, Answer.FAILED], ids=["done", "put back"])
def test_a_switch_that_was_done_or_put_the_old_value_back_is_sure(exposed, healthy):
    exposed.world.change_manager.healthy = healthy

    exposed.run()

    assert not switch_left_unsure(exposed.work, exposed.record.entries(exposed.work))
