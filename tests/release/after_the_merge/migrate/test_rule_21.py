"""Rule 21 for the migrations' runs: a run the module itself couldn't check is asked again with the
same ask, its same ask id, up to `TRIES` tries, then raises by name, so the work waits at Release
and is an alert past its limit (D-145). The Warden's retry asks the run again under its own name
with the same ask id, so the landlord gives the first run's answer and never runs it twice."""

import pytest

from sds.identity_and_secrets import migrate_call
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.this_round import TRIES
from sds.release.calls import CouldntCheckError
from sds.release.migrations import RUN_TRIES_USED
from tests.release.after_the_merge.deploys.conftest import retried, tried
from tests.release.after_the_merge.migrate.conftest import (
    COULDNT_RUN,
    FIRST,
    RUN_FIRST,
    Migrating,
    exited,
    headed,
    run_reply,
    run_with,
)
from tests.release.conftest import WORK, WORK_NAME


def test_rule_21_a_couldnt_check_is_asked_again_with_the_same_ask_then_raises():
    at = headed()
    first = run_with(at).call
    assert first is not None
    asks = [first.ask]
    for number in range(1, TRIES):
        at.reply(run_reply(FIRST, COULDNT_RUN), name=tried(RUN_FIRST, number))
        again = run_with(at).call
        assert again is not None and again.name == tried(RUN_FIRST, number + 1)
        asks.append(again.ask)
    assert len(set(asks)) == 1
    at.reply(run_reply(FIRST, COULDNT_RUN), name=tried(RUN_FIRST, TRIES))
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at)
    assert str(raised.value) == (
        f"{WORK}: Release couldn't check the migrations' run's reply, because {RUN_TRIES_USED}"
    )


def test_rule_21_on_the_conveyor_the_runs_tries_run_out_and_raise_with_nothing_deployed():
    migrating = Migrating()
    migrating.answers = {tried(RUN_FIRST, number): COULDNT_RUN for number in range(1, TRIES + 1)}
    migrating.steps_to(tried(RUN_FIRST, TRIES))
    assert migrating.flow.step().kind is StepKind.REPLIED
    migrating.raised(CouldntCheckError)
    assert len({run.ask_id for run in migrating.runs_placed()}) == 1
    assert not any(name.startswith("the deploy") for name in migrating.names())


def test_rule_21_the_wardens_retry_of_a_failed_run_asks_with_the_same_ask_id():
    migrating = Migrating()
    migrating.answers = {RUN_FIRST: exited(1)}
    flow = migrating.steps_to(RUN_FIRST)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    migrating.retry(RUN_FIRST)
    migrating.answers[retried(RUN_FIRST, 1)] = exited(1)
    migrating.steps_to(retried(RUN_FIRST, 1))
    assert flow.step().kind is StepKind.REPLIED
    first, again = migrating.runs_placed()
    assert first.ask_id == again.ask_id == migrate_call.ask_id_of(WORK_NAME, first.commit, FIRST)
