"""D-157 A at the stage: what a failed health read after the release calls for. SDS can't say
whether the app was failing before the merge, and the candidate holds no statement: the stage raises
by name, saying the work waits for the Warden's retry, until a retry names the health read; then it
asks for the rollback without asking the health read again. A candidate with a statement is held
with nothing rolled back, retried or not (D-154 addition 3). `FailedHealth` is the one home of the
case, and `health_failed` reads it from the record alone, for the Warden's acts."""

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Outcome, Retried
from sds.orchestrator.stage_contract import Hold
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.app_back import RUNNING
from sds.watch_and_report.health_after import (
    HEALTH,
    FailedHealth,
    HealthFailedError,
    health_failed,
)
from sds.watch_and_report.revert import REVERT
from tests.orchestrator.conftest import START
from tests.watch_and_report.conftest import (
    BASE,
    COMMIT,
    COULDNT,
    FAILED,
    WORK,
    called,
    health_due,
    health_reply,
)

A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)
WARDEN_ACTOR = Actor(ActorKind.WARDEN, "the Warden")


def retry(name=HEALTH):
    return Retried(
        work=WORK,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=WARDEN_ACTOR,
        at=START,
        call_name=name,
    )


def unknown(statement=()):
    at = health_due(COULDNT).reply(HEALTH, health_reply(FAILED))
    at.made = [Candidate(commit=COMMIT, base=BASE, statement=statement)]
    return at


def test_unknown_before_raises_saying_the_work_waits_for_the_wardens_retry():
    raised = unknown().raised(HealthFailedError)
    assert raised.failing_before is None
    assert str(raised).endswith(
        "the work waits for the Warden's retry, which asks for the rollback and the hold"
    )


def test_after_the_wardens_retry_of_the_health_read_the_stage_asks_for_the_rollback():
    at = unknown()
    at.extra.append(retry())
    assert called(at.run()).name == RUNNING


def test_a_retry_naming_another_call_asks_no_rollback():
    at = unknown()
    at.extra.append(retry(name=REVERT))
    at.raised(HealthFailedError)


@pytest.mark.parametrize("retried", [False, True], ids=["before the retry", "after it"])
def test_a_candidate_with_a_statement_is_held_with_nothing_rolled_back(retried):
    at = unknown(A_STATEMENT)
    if retried:
        at.extra.append(retry())
    returned = at.run()
    assert returned.outcome is Outcome.HELD
    assert returned.held == Hold(HEALTH, None)


@pytest.mark.parametrize(
    ("before", "statement", "retried", "rolls_back", "waits", "holds"),
    [
        (False, False, False, True, False, False),
        (False, True, False, False, False, True),
        (None, False, False, False, True, False),
        (None, False, True, True, False, False),
        (None, True, False, False, False, True),
        (None, True, True, False, False, True),
        (True, False, False, False, False, False),
        (True, False, True, False, False, False),
        (True, True, False, False, False, False),
        (True, True, True, False, False, False),
    ],
)
def test_what_a_failed_health_read_calls_for(before, statement, retried, rolls_back, waits, holds):
    failed = FailedHealth(failing_before=before, statement=statement, retried=retried)
    assert (failed.rolls_back, failed.waits_for_the_retry, failed.holds_as_it_is) == (
        rolls_back,
        waits,
        holds,
    )


def test_health_failed_reads_no_case_from_a_health_read_whose_ask_cant_be_read():
    """The stage's own tests ask with made-up words, which the record's reader can't read."""
    assert health_failed(unknown().given()) is None


def test_health_failed_reads_no_case_before_the_health_read_has_a_reply():
    assert health_failed(health_due(COULDNT).given()) is None
