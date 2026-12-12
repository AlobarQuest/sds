"""D-154: a health read after the release that fails, for an app that wasn't failing before the
merge, and a candidate with no statement, asks the GitHub module's revert writer to roll the
merged commit back. Done and already there go on to the revert's head read, about the revert
commit; refused, for any reason, gives the work out as stuck on its reply; couldn't check is asked
again, then raised. Failing before, couldn't check before, a candidate with a statement, which is
held with nothing rolled back, and ended work ask no rollback."""

import pytest

from sds.make.candidate import Candidate
from sds.modules.github import head_call, revert_call
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.revert_answers import Why
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import REFUSED_LINE, REVERT, TRIES_USED
from sds.watch_and_report.revert_deploy import REVERT_HEAD
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    BASE,
    COMMIT,
    COULDNT,
    DEPLOYS,
    FAILED,
    MEMBER,
    MODULE_ACTOR,
    NOT_REVERTED,
    PASSED,
    REVERT_COMMIT,
    WORK,
    WRITTEN,
    AtWatch,
    branch,
    called,
    delete_reply,
    health_due,
    health_reply,
    read_reply,
    refused,
    revert_due,
    revert_reply,
    station,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")
A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)
DELETE = asked_to_delete(branch(1), COMMIT)


def test_after_the_failed_health_read_the_step_gives_the_rollback_from_the_record():
    call = called(revert_due().run())

    assert call.name == REVERT
    assert call.module == GITHUB
    assert call.ask == revert_call.ask(WORK, COMMIT, BASE)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


@pytest.mark.parametrize("answer", [WRITTEN, ALREADY_REVERTED], ids=["done", "already there"])
def test_done_and_already_there_go_on_to_the_head_read_of_the_revert_commit(answer):
    call = called(revert_due().reply(REVERT, revert_reply(answer)).run())

    assert call.name == REVERT_HEAD
    assert call.module == GITHUB
    assert call.ask == head_call.ask(REVERT_COMMIT)
    assert (call.may_act_on, call.may_delete) == ((), ())


@pytest.mark.parametrize("why", list(Why))
def test_refused_gives_the_work_out_as_stuck_on_its_reply_and_writes_nothing(why):
    githubs_reason = "Protected branch" if why is Why.GITHUB else None
    reply = revert_reply(refused(why, githubs_reason))

    returned = revert_due().reply(REVERT, reply).run()

    assert (returned.outcome, returned.line, returned.stuck_on) == (
        Outcome.STUCK,
        REFUSED_LINE,
        REVERT,
    )
    assert (reply.acted_on, reply.deleted) == ((), ())


def test_refused_after_an_asked_again_try_is_stuck_on_the_later_try():
    at = revert_due().reply(REVERT, revert_reply(NOT_REVERTED))
    at.reply(try_name(REVERT, 2), revert_reply(refused(Why.BRANCH_MOVED)))

    assert at.run().stuck_on == try_name(REVERT, 2)


def test_couldnt_check_is_asked_again_with_the_next_tries_name():
    returned = revert_due().reply(REVERT, revert_reply(NOT_REVERTED)).run()

    assert called(returned).name == try_name(REVERT, 2)
    assert called(returned).ask == revert_call.ask(WORK, COMMIT, BASE)


def test_after_the_last_try_couldnt_check_raises_with_this_calls_names():
    at = revert_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(REVERT, number), revert_reply(NOT_REVERTED))

    raised = at.raised(CouldntCheckError)

    assert str(raised) == (
        f"{WORK}: Watch and report couldn't check {revert_call.WHAT}'s reply, because {TRIES_USED}"
    )


def test_a_persons_reply_raises():
    reply = revert_reply(WRITTEN, by=WARDEN)
    revert_due().reply(REVERT, reply, stood_in_for=GITHUB).raised(NotByTheModuleError)


def test_an_unreadable_reply_raises():
    revert_due().reply(REVERT, Reply(by=MODULE_ACTOR, data="done")).raised(CouldntCheckError)


@pytest.mark.parametrize(
    "reply",
    [
        revert_reply(WRITTEN, acted_on=()),
        revert_reply(WRITTEN, acted_on=("member-2",)),
        revert_reply(refused(Why.BRANCH_MOVED), acted_on=(MEMBER,)),
        revert_reply(WRITTEN, deleted=(MEMBER,)),
    ],
    ids=["done, nothing", "done, another", "refused, the member", "deleted"],
)
def test_a_reply_that_acted_on_anything_but_its_answer_says_raises(reply):
    revert_due().reply(REVERT, reply).raised(ActedOnError)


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

    assert all(call.name != REVERT for call in calls)
    assert returned.outcome is Outcome.DONE
