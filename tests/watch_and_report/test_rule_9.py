"""Rule 9: a change that breaks the app never successfully rolled out. A health read that fails
after the release never gives Watch and report's done line, whatever the app's health was before
the merge, however far the rollback gets, and neither does
one that couldn't be checked. Held work never gives a done line on the conveyor, on any later
step."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import (
    BASE,
    COMMIT,
    COULDNT,
    DEPLOYS,
    FAILED,
    PASSED,
    AtWatch,
    health_due,
    health_reply,
    held,
    station,
)
from tests.watch_and_report.stuck.conftest import STUCK


@pytest.mark.parametrize("before", [FAILED, COULDNT, None])
def test_rule_9_a_failed_health_read_never_gives_a_done_line(before):
    health_due(before).reply(HEALTH, health_reply(FAILED)).raised(HealthFailedError)


@pytest.mark.parametrize(("due", "line", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_9_a_rollback_that_cant_go_on_never_gives_a_done_line(due, line, name):
    at = due()

    assert (at.run().outcome, at.run().outcome) == (Outcome.STUCK, Outcome.STUCK)


def test_rule_9_a_rollback_all_the_way_gives_the_hold_and_no_done_line():
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    _, returned = at.answer(station(healths=[FAILED], reads=[COMMIT, COMMIT, BASE]))

    held(returned)
    held(at.run())


def test_rule_9_held_work_never_gives_a_done_line_on_any_later_step():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, COMMIT, BASE], [PASSED, FAILED]
    flow = watching.run_to_watch_and_report()

    kinds = [flow.step().kind for _ in range(36)]

    assert kinds[-1] is StepKind.CHANGE_HELD
    assert StepKind.FINISHED not in kinds
    assert watching.lines() == []


def test_rule_9_a_health_read_that_couldnt_be_checked_never_gives_a_done_line():
    at = health_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(HEALTH, number), health_reply(COULDNT))

    at.raised(CouldntCheckError)
