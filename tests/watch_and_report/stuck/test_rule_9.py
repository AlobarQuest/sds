"""Rule 9: a change that breaks the app can be rolled back. After the Warden's retry of a refused
rollback, the stage asks the rollback again under a new name, never the health read again, so the
failed health check stands (D-158); once the rollback is written, the head read, the deploy, and
the read go on to the hold. After the retry of a head that moved, or of a refused deploy, the
written revert's kept reply stands (D-162): the head is read again, then the deploy asked again,
each under a new name. A later retry counts from the call it names."""

from sds.modules.github.revert_answers import Why
from sds.orchestrator.entries import Outcome
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.watch_and_report.conftest import HEAD_MOVED, REVERT_COMMIT, held, station
from tests.watch_and_report.stuck.conftest import (
    after_retry,
    moved_head,
    refused_deploy,
    refused_revert,
    retry,
)


def test_rule_9_the_wardens_retry_of_a_refused_rollback_asks_it_again_through_to_the_hold():
    at = retry(refused_revert(), REVERT)

    calls, returned = at.answer(station(reads=[REVERT_COMMIT]))

    assert [call.name for call in calls] == [
        after_retry(REVERT, 1),
        after_retry(REVERT_HEAD, 1),
        after_retry(REVERT_DEPLOY, 1),
        after_retry(REVERT_READ, 1),
    ]
    held(returned, after_retry(REVERT_READ, 1))


def test_rule_9_after_a_retry_of_a_moved_head_the_head_is_read_again_and_the_revert_kept():
    at = retry(moved_head(), REVERT_HEAD)

    calls, returned = at.answer(station(reads=[REVERT_COMMIT]))

    assert [call.name for call in calls] == [
        after_retry(REVERT_HEAD, 1),
        after_retry(REVERT_DEPLOY, 1),
        after_retry(REVERT_READ, 1),
    ]
    held(returned, after_retry(REVERT_READ, 1))


def test_rule_9_after_a_retry_of_a_refused_deploy_the_head_is_read_and_the_deploy_asked_again():
    at = retry(refused_deploy(), REVERT_DEPLOY)

    calls, returned = at.answer(station(reads=[REVERT_COMMIT]))

    assert [call.name for call in calls] == [
        after_retry(REVERT_HEAD, 1),
        after_retry(REVERT_DEPLOY, 1),
        after_retry(REVERT_READ, 1),
    ]
    held(returned, after_retry(REVERT_READ, 1))


def test_rule_9_a_head_that_moved_again_after_the_retry_is_stuck_again_and_a_second_retry_counts():
    at = retry(moved_head(), REVERT_HEAD)

    calls, stuck = at.answer(station(heads=[HEAD_MOVED]))
    retry(at, after_retry(REVERT_HEAD, 1))
    more, returned = at.answer(station(reads=[REVERT_COMMIT]))

    assert [call.name for call in calls] == [after_retry(REVERT_HEAD, 1)]
    assert (stuck.outcome, stuck.stuck_on) == (Outcome.STUCK, after_retry(REVERT_HEAD, 1))
    assert [call.name for call in more] == [
        after_retry(REVERT_HEAD, 2),
        after_retry(REVERT_DEPLOY, 2),
        after_retry(REVERT_READ, 2),
    ]
    held(returned, after_retry(REVERT_READ, 2))


def test_rule_9_a_retried_rollback_keeps_its_name_after_a_later_retry_of_the_head():
    at = retry(refused_revert(Why.BRANCH_MOVED), REVERT)

    calls, stuck = at.answer(station(heads=[HEAD_MOVED]))
    retry(at, after_retry(REVERT_HEAD, 1))
    more, returned = at.answer(station(reads=[REVERT_COMMIT]))

    assert [call.name for call in calls] == [after_retry(REVERT, 1), after_retry(REVERT_HEAD, 1)]
    assert (stuck.outcome, stuck.stuck_on) == (Outcome.STUCK, after_retry(REVERT_HEAD, 1))
    assert [call.name for call in more] == [
        after_retry(REVERT_HEAD, 2),
        after_retry(REVERT_DEPLOY, 2),
        after_retry(REVERT_READ, 2),
    ]
    held(returned, after_retry(REVERT_READ, 2))
