"""Release's stage alone, after the merge, for an app that deploys: the head read, then the deploy,
then reads of the running commit until the app reports the candidate's commit."""

import pytest

from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.release.deploy import DEPLOY, HEAD, HEAD_MOVED_LINE, READ, REFUSED_LINE, RUNNING
from sds.release.stage import PUT, merged_in_this_round
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    HEADS,
    REFUSED,
    THE_PART,
    deploy_reply,
    head_reply,
    headed,
    merged,
    read_name,
    reported,
    running_reply,
    started,
)
from tests.release.conftest import ANSWERS, COMMIT, TIP, AtRelease, put_reply


def run(at):
    return run_with(at, THE_PART)


def test_after_the_merge_the_head_read_is_asked_about_the_candidates_commit():
    returned = run(merged())
    assert returned.outcome is Outcome.CALL
    call = returned.call
    assert type(call) is ModuleCall
    assert (call.name, call.module) == (HEAD, GITHUB)
    assert call.ask == f'{{"commit":"{COMMIT}"}}'


def test_after_already_there_the_head_read_is_of_the_candidates_commit_not_the_replys():
    at = AtRelease().reply(put_reply(ANSWERS["already there"]))
    assert ANSWERS["already there"].commit == TIP
    call = run(at).call
    assert call is not None
    assert TIP not in call.ask
    assert COMMIT in call.ask


def test_a_head_at_the_candidates_commit_gives_the_deploy_call():
    returned = run(headed())
    call = returned.call
    assert returned.outcome is Outcome.CALL
    assert type(call) is ModuleCall
    assert (call.name, call.module) == (DEPLOY, SECRET_STORE)
    assert call.ask == f'{{"resource":"{THE_PART.app}","commit":"{COMMIT}"}}'


def test_another_head_gives_the_work_out_as_stuck_on_the_head_reads_reply():
    at = merged().reply(head_reply(HEADS["another"]), name=HEAD)
    returned = run(at)
    assert returned.outcome is Outcome.STUCK
    assert (returned.line, returned.stuck_on) == (HEAD_MOVED_LINE, HEAD)
    assert (returned.call, returned.names, returned.facts) == (None, (), ())


def test_the_moved_heads_line_says_stuck_and_no_deploy_asked_not_failed():
    assert HEAD_MOVED_LINE == (
        "the default branch's head isn't the candidate's commit, so the work is stuck at Release "
        "and no deploy was asked"
    )
    assert "failed" not in HEAD_MOVED_LINE


def test_started_gives_the_running_commit_read():
    returned = run(started())
    call = returned.call
    assert returned.outcome is Outcome.CALL
    assert type(call) is ModuleCall
    assert (call.name, call.module) == (READ, RUNNING_COMMIT)
    assert call.ask == f'{{"host":"{THE_PART.running_commit_host}","path":"/version"}}'


def test_refused_gives_the_work_out_as_stuck_on_the_deploys_reply():
    at = headed().reply(deploy_reply(REFUSED), name=DEPLOY)
    returned = run(at)
    assert returned.outcome is Outcome.STUCK
    assert (returned.line, returned.stuck_on) == (REFUSED_LINE, DEPLOY)
    assert (returned.call, returned.names, returned.facts) == (None, (), ())
    assert "GitHub" not in returned.line


@pytest.mark.parametrize("refusal", [Refusal.COMMIT_NOT_ON_BRANCH, Refusal.BUILD_FAILED])
def test_a_deploys_own_refusal_gives_the_work_out_as_stuck_on_its_reply(refusal):
    refused = DeployAnswer(Deploy.REFUSED, refusal=refusal)
    returned = run(headed().reply(deploy_reply(refused), name=DEPLOY))
    assert (returned.outcome, returned.line, returned.stuck_on) == (
        Outcome.STUCK,
        REFUSED_LINE,
        DEPLOY,
    )
    assert returned.call is None


def test_the_candidates_commit_reported_gives_the_done_line_naming_it():
    returned = run(started().reply(running_reply(), name=READ))
    assert returned.outcome is Outcome.DONE
    assert returned.line == f"the candidate's commit {COMMIT} {RUNNING}"
    assert returned.line == (
        f"the candidate's commit {COMMIT} is on the default branch, and the app reports it running"
    )
    assert (returned.call, returned.names, returned.facts, returned.stuck_on) == (
        None,
        (),
        (),
        None,
    )


def test_the_done_line_never_names_the_later_commit_the_writes_reply_names():
    at = AtRelease().reply(put_reply(ANSWERS["already there"]))
    at.reply(head_reply(), name=HEAD).reply(deploy_reply(), name=DEPLOY)
    returned = run(at.reply(running_reply(), name=READ))
    assert returned.outcome is Outcome.DONE
    assert TIP not in returned.line
    assert COMMIT in returned.line


def test_another_commit_reported_gives_a_new_read_and_a_third_with_no_tries_spent():
    at = started().reply(running_reply(reported(TIP)), name=READ)
    second = run(at).call
    assert second is not None
    assert second.name == f"{READ}, read 2" == read_name(2)
    at.reply(running_reply(reported(TIP)), name=read_name(2))
    third = run(at).call
    assert third is not None
    assert third.name == f"{READ}, read 3"
    assert second.ask == third.ask
    assert "try" not in third.name


def test_a_later_read_reporting_the_candidates_commit_gives_the_done_line():
    at = started().reply(running_reply(reported(TIP)), name=READ)
    at.reply(running_reply(), name=read_name(2))
    returned = run(at)
    assert returned.outcome is Outcome.DONE
    assert returned.line == f"the candidate's commit {COMMIT} {RUNNING}"


def test_the_write_stays_merged_through_every_call():
    at = started().reply(running_reply(reported(TIP)), name=READ)
    at.reply(running_reply(reported(TIP)), name=read_name(2))
    assert merged_in_this_round(at.given()) is True
    for at in (merged(), headed(), started()):
        assert merged_in_this_round(at.given()) is True


def test_no_call_is_read_before_the_merge_landed():
    at = AtRelease().reply(put_reply(ANSWERS["couldn't check"]))
    at.reply(head_reply(), name=HEAD)
    returned = run(at)
    assert returned.call is not None
    assert returned.call.name == f"{PUT}, try 2"
