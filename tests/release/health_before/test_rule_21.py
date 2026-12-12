"""Rule 21 for the health read before the merge: a step run twice gives the same call, and a read
run twice does no harm. Its couldn't check is asked again up to `TRIES` tries, then raises by name,
so the work waits at Release and is alerted past its limit."""

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.this_round import TRIES
from sds.release.calls import CouldntCheckError
from sds.release.failing_before import failing_before_the_merge
from sds.release.health_before import HEALTH
from sds.release.stage import ReleaseStage
from tests.release.conftest import ANSWERS, WORK
from tests.release.health_before.conftest import COULDNT, FAILED, Before, tried


def test_rule_21_a_step_run_twice_gives_the_same_health_call():
    given = Before().given()
    first, again = ReleaseStage().run(given), ReleaseStage().run(given)
    assert first == again
    assert first.call is not None
    assert first.call.name == HEALTH


def test_rule_21_a_read_run_twice_does_no_harm():
    given = Before().health(FAILED).given()
    assert ReleaseStage().run(given) == ReleaseStage().run(given)
    entries = Before().health(FAILED).write(ANSWERS["done"]).entries()
    assert failing_before_the_merge(entries, WORK, 1) is True
    assert failing_before_the_merge(entries, WORK, 1) is True


def test_rule_21_couldnt_check_is_asked_again_then_raises_after_the_last_try():
    before = Before()
    for number in range(1, TRIES):
        before.health(COULDNT, name=tried(HEALTH, number))
        returned = before.run()
        assert isinstance(returned.call, ModuleCall)
        assert returned.call.name == tried(HEALTH, number + 1)
    before.health(COULDNT, name=tried(HEALTH, TRIES))
    with pytest.raises(CouldntCheckError):
        before.run()
