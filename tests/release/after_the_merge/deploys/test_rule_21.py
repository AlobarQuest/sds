"""Rule 21 for an app that deploys: a call the module itself couldn't check is asked again with the
same ask, up to `TRIES` tries, then raises by name with the call's own reason. A retry by the
Warden asks each call afresh, under its own name, with tries of its own."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES
from sds.release.calls import CouldntCheckError
from sds.release.deploy import (
    DEPLOY,
    DEPLOY_TRIES_USED,
    HEAD,
    HEAD_TRIES_USED,
    READ,
    READ_TRIES_USED,
)
from sds.release.health_before import HEALTH
from sds.release.stage import PUT
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    COULDNT_DEPLOY,
    COULDNT_READ,
    HEADS,
    REFUSED,
    THE_PART,
    Deploying,
    deploy_reply,
    head_reply,
    headed,
    merged,
    read_name,
    reported,
    retried,
    running_reply,
    started,
    tried,
)
from tests.release.conftest import TIP, WORK

CALLS = {
    "the head read": (merged, HEAD, lambda: head_reply(HEADS["couldn't check"]), HEAD_TRIES_USED),
    "the deploy": (headed, DEPLOY, lambda: deploy_reply(COULDNT_DEPLOY), DEPLOY_TRIES_USED),
    "the running-commit read": (
        started,
        READ,
        lambda: running_reply(COULDNT_READ),
        READ_TRIES_USED,
    ),
}


@pytest.mark.parametrize("what", CALLS.keys())
def test_rule_21_a_couldnt_check_is_asked_again_with_the_same_ask_then_raises(what):
    at, name, reply, reason = CALLS[what]
    at = at()
    first = run_with(at, THE_PART).call
    assert first is not None
    asks = [first.ask]
    for number in range(1, TRIES):
        at.reply(reply(), name=tried(name, number))
        again = run_with(at, THE_PART).call
        assert again is not None
        assert again.name == tried(name, number + 1)
        asks.append(again.ask)
    assert len(set(asks)) == 1
    at.reply(reply(), name=tried(name, TRIES))
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value) == f"{WORK}: Release couldn't check {what}'s reply, because {reason}"


def test_rule_21_each_reason_names_the_module_that_couldnt_check():
    assert "the GitHub module" in HEAD_TRIES_USED
    assert "the secret store module" in DEPLOY_TRIES_USED
    assert "the running-commit module" in READ_TRIES_USED


def test_rule_21_a_later_read_has_tries_of_its_own():
    at = started().reply(running_reply(reported(TIP)), name=READ)
    at.reply(running_reply(COULDNT_READ), name=read_name(2))
    call = run_with(at, THE_PART).call
    assert call is not None
    assert call.name == f"{READ}, read 2, try 2"


def test_rule_21_on_the_conveyor_the_deploys_tries_run_out_and_raise():
    deploying = Deploying()
    deploying.answers = {tried(DEPLOY, number): COULDNT_DEPLOY for number in range(1, TRIES + 1)}
    deploying.steps_to(tried(DEPLOY, TRIES))
    assert deploying.flow.step().kind is StepKind.REPLIED
    raised = deploying.raised(CouldntCheckError)
    assert str(raised).endswith(DEPLOY_TRIES_USED)
    asks = {called.call.ask for called in deploying.calls() if called.call.name.startswith(DEPLOY)}
    assert len(asks) == 1


def test_rule_21_the_wardens_retry_of_a_refused_deploy_asks_afresh_with_fresh_tries():
    deploying = Deploying()
    deploying.answers = {DEPLOY: REFUSED}
    flow = deploying.steps_to(DEPLOY)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    [stuck] = deploying.stuck()
    assert stuck.call_name == DEPLOY
    deploying.retry(DEPLOY)
    again = retried(DEPLOY, 1)
    deploying.answers[again] = COULDNT_DEPLOY
    deploying.steps_to(tried(again, 2))
    names = deploying.names()
    assert names[names.index(DEPLOY) + 1 :] == [
        retried(HEALTH, 1),
        retried(PUT, 1),
        retried(HEAD, 1),
        again,
        tried(again, 2),
    ]


def test_rule_21_the_wardens_retry_of_a_waiting_read_reads_under_the_suffixed_name():
    deploying = Deploying()
    deploying.answers = {READ: reported(TIP), read_name(2): reported(TIP)}
    flow = deploying.steps_to(read_name(2))
    assert flow.step().kind is StepKind.REPLIED
    deploying.retry(read_name(2))
    deploying.steps_to(read_name(1, retry=1))
    assert deploying.names()[-4:] == [
        retried(PUT, 1),
        retried(HEAD, 1),
        retried(DEPLOY, 1),
        f"{READ}, after the Warden's retry 1",
    ]
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    [line] = deploying.release_lines()
    assert line.outcome is Outcome.DONE


def moved_then_retried(head_after_the_retry):
    """On the conveyor, a moved head gives the work out as stuck on the head read; the Warden
    retries it, and the head read after the retry answers `head_after_the_retry`."""
    deploying = Deploying()
    deploying.answers = {HEAD: HEADS["another"], retried(HEAD, 1): head_after_the_retry}
    flow = deploying.steps_to(HEAD)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    [stuck] = deploying.stuck()
    assert stuck.call_name == HEAD
    deploying.retry(HEAD)
    deploying.steps_to(retried(HEAD, 1))
    assert flow.step().kind is StepKind.REPLIED
    return deploying


def test_rule_21_the_wardens_retry_of_a_moved_head_asks_the_write_then_reads_the_head_again():
    deploying = moved_then_retried(HEADS["the candidate's"])
    names = deploying.names()
    assert names[names.index(HEAD) + 1 :] == [
        retried(HEALTH, 1),
        retried(PUT, 1),
        retried(HEAD, 1),
    ]
    assert deploying.landlord.placed == []


def test_rule_21_after_the_retry_a_head_at_the_candidates_commit_goes_on_to_the_deploy():
    deploying = moved_then_retried(HEADS["the candidate's"])
    assert deploying.flow.step().kind is StepKind.RAN
    assert deploying.names()[-1] == retried(DEPLOY, 1)
    assert deploying.flow.step().kind is StepKind.REPLIED
    [placed] = deploying.landlord.placed
    assert placed.call.name == retried(DEPLOY, 1)


def test_rule_21_after_the_retry_a_head_still_moved_is_stuck_on_the_suffixed_head_read():
    deploying = moved_then_retried(HEADS["another"])
    assert deploying.flow.step().kind is StepKind.STUCK
    assert [stuck.call_name for stuck in deploying.stuck()] == [HEAD, retried(HEAD, 1)]
    assert deploying.landlord.placed == []
    assert deploying.release_lines() == []
