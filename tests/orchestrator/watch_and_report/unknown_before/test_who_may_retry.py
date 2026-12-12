"""D-157 A on the conveyor: the Warden's retry of work waiting at Watch and report is taken only for
a failed health read after the release when SDS can't say whether the app was failing before the
merge, and the candidate holds no statement, past Watch and report's limit. Every other case is
refused in fixed words and adds nothing, though the record itself would take a retry naming any
reply there (`tests/record/test_retried_check.py`): the Warden's act is what narrows it.

The close of a candidate with a statement whose app SDS couldn't say was failing before keeps the
account of the running commit: its hold is a later piece (D-154 addition 3)."""

from dataclasses import replace

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Replied, Retried
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stage_account import READ as ACCOUNT_READ
from sds.orchestrator.stages import Stage
from sds.orchestrator.waiting import waits_for_the_wardens_retry
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.read_again import READ
from tests.orchestrator.close_waiting.conftest import WAITING_ON, waiting_on
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.orchestrator.watch_and_report.stuck.conftest import close, wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import (
    A_STATEMENT,
    SECOND,
    failing,
    past,
    place_of,
)
from tests.watch_and_report.conftest import COULDNT, FAILED, PASSED


def refused(watching, why=CantRetry.NOT_STUCK_OR_WAITING):
    answer = wardens_retry(watching)
    assert answer.taken is Taken.REFUSED
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {why.value}"
    assert watching.flow.of(Retried) == []


def the_record_takes(watching, name):
    """The record itself takes a retry naming the reply `name` at Watch and report."""
    flow = watching.flow
    [reply] = [
        entry
        for entry in flow.of(Replied)
        if (entry.stage, entry.call_name) == (Stage.WATCH_AND_REPORT, name)
    ]
    retry = Retried(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=reply.round,
        by=flow.warden,
        at=flow.now,
        call_name=name,
    )
    flow.record.add(retry)
    assert flow.of(Retried) == [retry]


CASES = {
    "already failing before": lambda: failing(FAILED),
    "already failing, with a statement": lambda: failing(FAILED, A_STATEMENT),
    "unknown before, with a statement": lambda: failing(COULDNT, A_STATEMENT),
    "passing before, with a statement": lambda: failing(PASSED, A_STATEMENT),
}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_a_retry_of_a_failed_health_read_that_isnt_the_unknown_case_is_refused(case):
    watching = case()
    watching.flow.now = past(watching)
    refused(watching)
    the_record_takes(watching, HEALTH)


@pytest.mark.parametrize("how", WAITING_ON)
def test_a_retry_of_work_waiting_on_the_running_commit_is_refused(how):
    watching = waiting_on(how)
    refused(watching)
    the_record_takes(watching, READ)


def test_a_retry_of_unknown_before_work_within_its_limit_is_refused():
    watching = failing()
    watching.flow.now = past(watching) - SECOND
    refused(watching)


def test_a_retry_after_a_passed_health_read_is_refused_as_finished():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT]
    watching.healths = [COULDNT, PASSED]
    assert watching.run().kind is StepKind.FINISHED
    watching.flow.now = past(watching)
    refused(watching, CantRetry.FINISHED)
    the_record_takes(watching, HEALTH)


def test_the_unknown_case_is_taken():
    watching = failing()
    watching.flow.now = past(watching)
    assert wardens_retry(watching) == STORED


def test_the_close_of_unknown_before_work_with_a_statement_keeps_the_running_commits_account():
    watching = failing(COULDNT, A_STATEMENT)
    watching.flow.now = past(watching)
    assert close(watching) == STORED
    [closed] = watching.flow.of(Closed)
    assert closed.account == ACCOUNT_READ.format(commit=COMMIT)


def test_work_whose_latest_reply_isnt_the_health_reads_waits_for_no_retry():
    """The retry names the latest reply where the work stands, so it's taken only when that reply is
    the failed health read's."""
    watching = failing()
    flow = watching.flow
    place = place_of(watching)
    kept = flow.record.entries(flow.work)
    assert place.replied is not None
    another = replace(place, replied=replace(place.replied, call_name=READ))

    alerted = flow.orchestrator.past_limit(flow.work, past(watching))
    assert waits_for_the_wardens_retry(place, kept, alerted)
    assert not waits_for_the_wardens_retry(another, kept, alerted)
