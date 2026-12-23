"""D-154, D-158: once the app is back on the commit before the merge, held, and healthy, the
default branch follows it. The revert is written on a branch of its own that the work names, the
checks the default branch requires are read on it until they're done, and the default branch moves
to it. Then the stage gives back the hold again, and the revert's branch is deleted. Who's rolled
back at all: an app that wasn't failing before the merge, or that SDS can't say was, retried, with
no statement in its candidate, and work that hasn't ended."""

import pytest

from sds.make.candidate import Candidate
from sds.modules.github import member_checks_call, put_call, revert_call
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.app_back import ROLLBACK_READ, RUNNING
from sds.watch_and_report.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import CHECKS, FOLLOWED_LINE, PUT, REVERT
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    BASE,
    CHECKS_NOT_DONE,
    COMMIT,
    COULDNT,
    DEPLOYS,
    FAILED,
    MEMBER,
    MODULE_ACTOR,
    NO_CHECKS,
    NOT_REVERTED,
    PASSED,
    PUT_COULDNT,
    PUT_MERGED,
    REVERT_COMMIT,
    ROLLBACK,
    WRITTEN,
    AtWatch,
    branch,
    called,
    checks_due,
    checks_reply,
    delete_reply,
    followed,
    health_due,
    health_reply,
    held,
    put_due,
    put_refused,
    put_reply,
    read_reply,
    revert_due,
    revert_reply,
    station,
    the_reverts_branch,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")
A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)
DELETE = asked_to_delete(branch(1), COMMIT)


def test_the_revert_is_asked_from_the_record_on_a_branch_the_work_names():
    call = called(revert_due().run())

    assert (call.name, call.module) == (REVERT, GITHUB)
    assert revert_call.asked(call.ask) == ROLLBACK
    assert ROLLBACK.branch != branch(1)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


@pytest.mark.parametrize("answer", [WRITTEN, ALREADY_REVERTED], ids=["done", "already there"])
def test_a_written_revert_has_the_members_checks_read_on_it(answer):
    call = called(checks_due(answer).run())

    assert (call.name, call.module) == (CHECKS, GITHUB)
    assert call.ask == member_checks_call.ask(REVERT_COMMIT)
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_a_check_not_done_gives_the_next_read_and_moves_nothing():
    at = checks_due().takes(CHECKS, checks_reply(CHECKS_NOT_DONE))

    assert called(at.run()).name == f"{CHECKS}, read 2"


def test_past_the_limit_a_check_that_then_passed_goes_on():
    """The read out as the limit passes is still read, so a late pass isn't thrown away."""
    at = checks_due().takes(CHECKS, checks_reply(CHECKS_NOT_DONE))
    at.takes(f"{CHECKS}, read 2", checks_reply())
    at.past_limit = True

    assert called(at.run()).name == PUT


@pytest.mark.parametrize("answer", [None, NO_CHECKS], ids=["passed", "none required"])
def test_checks_that_passed_or_none_required_move_the_default_branch(answer):
    at = put_due() if answer is None else put_due(answer)

    call = called(at.run())

    assert (call.name, call.module) == (PUT, GITHUB)
    assert call.ask == put_call.ask(REVERT_COMMIT, COMMIT)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


@pytest.mark.parametrize("answer", [None, PUT_MERGED], ids=["moved", "merged by a pull request"])
def test_the_default_branch_holding_the_revert_deletes_its_branch_and_gives_the_hold(answer):
    at = put_due().takes(PUT, put_reply() if answer is None else put_reply(answer))

    delete = called(at.run())

    assert delete.name == asked_to_delete(the_reverts_branch(), REVERT_COMMIT)
    assert delete.may_delete == (the_reverts_branch(),)
    at.takes(delete.name, delete_reply(the_reverts_branch(), REVERT_COMMIT, BranchDelete.DELETED))
    held(at.run())
    assert at.run().line == FOLLOWED_LINE


@pytest.mark.parametrize("due", [checks_due, put_due])
def test_the_reverts_branch_stays_until_the_default_branch_holds_it(due):
    assert called(due().run()).may_delete == ()


def test_ended_work_deletes_the_reverts_branch_it_left():
    at = put_due().takes(PUT, put_reply(put_refused()))
    at.ended = True

    assert called(at.run()).may_delete == (the_reverts_branch(),)


COULDNT_CALLS = {
    "revert": (revert_due, REVERT, revert_reply(NOT_REVERTED)),
    "put": (put_due, PUT, put_reply(PUT_COULDNT)),
}


@pytest.mark.parametrize(("due", "name", "reply"), COULDNT_CALLS.values(), ids=COULDNT_CALLS.keys())
def test_couldnt_check_asks_the_same_again_under_the_next_tries_name(due, name, reply):
    at = due()
    first = called(at.run())

    for number in range(1, TRIES):
        at.takes(try_name(name, number), reply)
        assert called(at.run()).ask == first.ask


CALLS = {
    "revert": (revert_due, REVERT, lambda **said: revert_reply(**said)),
    "checks": (checks_due, CHECKS, lambda **said: checks_reply(**said)),
    "put": (put_due, PUT, lambda **said: put_reply(**said)),
}


@pytest.mark.parametrize(("due", "name", "reply"), CALLS.values(), ids=CALLS.keys())
def test_a_persons_reply_raises(due, name, reply):
    due().reply(name, reply(by=WARDEN), stood_in_for=GITHUB).raised(NotByTheModuleError)


@pytest.mark.parametrize(("due", "name", "reply"), CALLS.values(), ids=CALLS.keys())
def test_an_unreadable_reply_raises(due, name, reply):
    due().reply(name, Reply(by=MODULE_ACTOR, data="done")).raised(CouldntCheckError)


@pytest.mark.parametrize(("due", "name", "reply"), CALLS.values(), ids=CALLS.keys())
def test_a_reply_that_acted_on_anything_but_its_answer_says_raises(due, name, reply):
    due().reply(name, reply(acted_on=("member-2",))).raised(ActedOnError)


@pytest.mark.parametrize(
    ("before", "failing_before"), [(FAILED, True), (COULDNT, None), (None, None)]
)
def test_failing_or_couldnt_check_before_raises_and_asks_no_rollback(before, failing_before):
    at = health_due(before).reply(HEALTH, health_reply(FAILED))

    raised = at.raised(HealthFailedError)

    assert raised.failing_before is failing_before


def test_a_candidate_with_a_statement_is_held_and_asks_no_rollback():
    made: list[Candidate | None] = [Candidate(commit=COMMIT, base=BASE, statement=A_STATEMENT)]
    at = AtWatch(made=made, deployed=True, part=DEPLOYS, before=PASSED)
    at.reply(DELETE, delete_reply(branch(1), COMMIT, BranchDelete.DELETED))
    at.reply(READ, read_reply(COMMIT)).reply(HEALTH, health_reply(FAILED))

    returned = at.run()

    assert (returned.outcome, returned.call) == (Outcome.HELD, None)


def test_ended_work_asks_no_rollback():
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED, ended=True)

    calls, returned = at.answer(station(healths=[FAILED]))

    assert all(call.name != RUNNING for call in calls)
    assert returned.outcome is Outcome.DONE


def test_the_whole_rollback_asks_each_call_once_in_its_order():
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    calls, returned = at.answer(station(healths=[FAILED], reads=[COMMIT, COMMIT, BASE]))

    names = [call.name for call in calls]
    assert names.index(RUNNING) < names.index(ROLLBACK_READ) < names.index(REVERT)
    assert names[-3:] == [CHECKS, PUT, asked_to_delete(the_reverts_branch(), REVERT_COMMIT)]
    assert len(set(names)) == len(names)
    held(returned)
    assert followed().given().revert_branches()[0].branch == the_reverts_branch()
