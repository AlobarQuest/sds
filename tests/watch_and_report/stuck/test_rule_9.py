"""Rule 9: a change that breaks the app can be rolled back. After the Warden's retry of a stuck
rollback, the stage asks the step it's stuck on again under a new name, and every step after it,
never the health read after the release, so the failed health check stands (D-158). Before the app
is back, the retry starts again from what the app runs, so nothing is deployed on an old answer
(D-162); once it's back, the kept replies before the step stand, and nothing is deployed again. A
later retry counts from the call it names."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.watch_and_report.app_back import (
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
)
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.watch_and_report.conftest import BASE, COMMIT, held, put_refused, station
from tests.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    BEFORE_THE_HOLD,
    after_retry,
    refused_revert,
    retry,
)

BACK = (RUNNING, ROLLBACK_DEPLOY, ROLLBACK_READ)
FOLLOWS = (ROLLBACK_HEALTH, REVERT, CHECKS, PUT)


def _rollbacks(calls):
    """The names of the calls, without the delete of the revert's branch at the end."""
    return [call.name for call in calls if not call.may_delete]


@pytest.mark.parametrize("way", BEFORE_THE_HOLD)
def test_rule_9_a_retry_before_the_app_is_back_reads_what_it_runs_again_first(way):
    due, _, name = BEFORE_THE_HOLD[way]
    at = retry(due(), name)

    calls, returned = at.answer(station(reads=[COMMIT, BASE]))

    assert _rollbacks(calls) == [after_retry(each, 1) for each in (*BACK, *FOLLOWS)]
    held(returned, after_retry(ROLLBACK_READ, 1))


@pytest.mark.parametrize("way", BEFORE_THE_HOLD)
def test_rule_9_a_retry_that_finds_the_app_back_deploys_nothing(way):
    due, _, name = BEFORE_THE_HOLD[way]
    at = retry(due(), name)

    calls, returned = at.answer(station(reads=[BASE, BASE]))

    assert after_retry(ROLLBACK_DEPLOY, 1) not in _rollbacks(calls)
    held(returned, after_retry(ROLLBACK_READ, 1))


@pytest.mark.parametrize("way", AFTER_THE_HOLD)
def test_rule_9_a_retry_once_the_app_is_back_asks_from_the_step_it_is_stuck_on(way):
    due, _, name = AFTER_THE_HOLD[way]
    step = next(at for at, each in enumerate(FOLLOWS) if name.startswith(each))
    at = retry(due(), name)

    calls, returned = at.answer(station())

    assert _rollbacks(calls) == [after_retry(each, 1) for each in FOLLOWS[step:]]
    held(returned)


def test_rule_9_a_later_retry_counts_from_the_call_it_names():
    at = retry(refused_revert(), REVERT)
    _, stuck = at.answer(station(puts=[put_refused()]))
    assert (stuck.outcome, stuck.stuck_on) == (Outcome.STUCK, after_retry(PUT, 1))

    calls, returned = retry(at, after_retry(PUT, 1)).answer(station())

    assert _rollbacks(calls) == [after_retry(PUT, 2)]
    held(returned)
