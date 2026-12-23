"""Rule 21, for a rotation's switch: its tries are spread out by the setting's pause, so an outage
at the store shorter than the pauses needs no person. The pause holds up nothing else: each pass
ends, and it counts by the clock."""

from datetime import timedelta

from sds.identity_and_secrets.rotation_call import Step
from sds.orchestrator.entries import Called
from sds.release.switch_pause import SWITCH_PAUSE
from tests.instance.run.conftest import let_the_work_off_the_loop_finish
from tests.instance.run.rotation_finishes.conftest import MAIN


def passes_without_waiting(rotating, times=5):
    for _ in range(times):
        rotating.runner.one_pass()
        let_the_work_off_the_loop_finish()


def test_rule_21_each_later_try_of_the_switch_waits_the_pause(rotating, settings):
    pause = settings.value_of(SWITCH_PAUSE)
    rotating.refused = {MAIN}
    rotating.passes(until=lambda: len(rotating.switches()) == 1)

    for tried in (1, 2):
        passes_without_waiting(rotating)
        rotating.later(pause - 1)
        passes_without_waiting(rotating)
        assert len(rotating.switches()) == tried
        rotating.later(1)
        passes_without_waiting(rotating)
        assert len(rotating.switches()) == tried + 1
    first, second, third = [each.at for each in rotating.switches()]
    assert min(second - first, third - second) >= timedelta(seconds=pause)


def test_rule_21_an_outage_shorter_than_the_pauses_needs_no_retry(rotating, settings):
    rotating.refused = {MAIN}
    rotating.passes(until=lambda: len(rotating.switches()) == 1)
    passes_without_waiting(rotating)
    rotating.refused = set()

    assert rotating.passes()

    assert len(rotating.switches()) == 2


def test_rule_21_the_first_try_after_the_wardens_retry_waits_no_pause(rotating):
    rotating.refused = {MAIN}
    rotating.passes(until=lambda: len(rotating.switches()) == 3)
    rotating.refused = set()
    rotating.retry()

    passes_without_waiting(rotating)

    assert len(rotating.switches()) == 4
    assert [each.name for each in rotating.of(Called)].count(Step.KEEP.value) == 1
