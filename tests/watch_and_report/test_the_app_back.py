"""D-154, D-162: after a failed health read, for an app that wasn't failing before the merge and a
candidate with no statement, the app goes back first. The stage reads what the app reports it runs.
The merged commit, whatever the default branch holds, asks the landlord to deploy the commit before
the merge, then reads until the app reports it, which gives back the hold; once the hold is in the
record, the app's health is read. The commit before the merge is there already, so nothing is
deployed; any other commit, or couldn't check, deploys nothing."""

import pytest

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github import revert_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.health import call as health
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.app_back import (
    ANOTHER_COMMIT_LINE,
    DEPLOY_TRIES_USED,
    DEPLOY_WHAT,
    HELD_LINE,
    NOT_BACK_LINE,
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
    UNREAD_LINE,
)
from sds.watch_and_report.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.revert import REVERT
from tests.watch_and_report.conftest import (
    BASE,
    COMMIT,
    DEPLOY_REFUSED,
    DEPLOYS,
    HOST,
    MEMBER,
    MODULE_ACTOR,
    NOT_DEPLOYED,
    OTHER,
    PATH,
    WORK,
    back_due,
    called,
    deploy_due,
    deploy_reply,
    health_again_due,
    health_reply,
    held,
    hold_due,
    read_reply,
    rollback_due,
    station,
    stuck,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")


def test_after_the_failed_health_read_the_app_is_asked_what_it_runs():
    call = called(rollback_due().run())

    assert (call.name, call.module) == (RUNNING, running_commit.MODULE)
    assert running_commit.asked(call.ask) == (HOST, PATH)
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_the_merged_commit_asks_the_landlord_for_the_commit_before_the_merge():
    call = called(deploy_due().run())

    assert (call.name, call.module) == (ROLLBACK_DEPLOY, SECRET_STORE)
    assert call.ask == deploy_call.ask(DEPLOYS.app, BASE)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_another_commit_is_stuck_on_the_read_and_deploys_nothing():
    calls, returned = rollback_due().answer(station(reads=[OTHER]))

    assert [call.name for call in calls] == [RUNNING]
    stuck(returned, ANOTHER_COMMIT_LINE, RUNNING)


def test_couldnt_check_in_every_try_is_stuck_and_deploys_nothing():
    calls, returned = rollback_due().answer(station(reads=[None] * TRIES))

    assert [call.name for call in calls] == [try_name(RUNNING, n) for n in range(1, TRIES + 1)]
    stuck(returned, UNREAD_LINE, try_name(RUNNING, TRIES))


def test_the_commit_before_the_merge_deploys_nothing_and_is_read_again():
    at = rollback_due().takes(RUNNING, read_reply(BASE))

    assert called(at.run()).name == ROLLBACK_READ


def test_a_started_deploy_gives_the_read_after_it():
    call = called(back_due().run())

    assert (call.name, call.module) == (ROLLBACK_READ, running_commit.MODULE)
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_the_deploys_couldnt_check_is_asked_again_then_raised():
    at = deploy_due()
    for number in range(1, TRIES + 1):
        assert called(at.run()).ask == deploy_call.ask(DEPLOYS.app, BASE)
        at.takes(try_name(ROLLBACK_DEPLOY, number), deploy_reply(NOT_DEPLOYED))

    raised = at.raised(CouldntCheckError)

    assert str(raised) == (
        f"{WORK}: Watch and report couldn't check {DEPLOY_WHAT}'s reply, because "
        f"{DEPLOY_TRIES_USED}"
    )


def test_the_app_reporting_the_commit_before_the_merge_gives_back_the_hold():
    returned = hold_due().run()

    held(returned)
    assert returned.line == HELD_LINE


def test_the_failed_commit_still_reported_gives_the_next_read_and_then_the_hold_on_it():
    at = back_due().takes(ROLLBACK_READ, read_reply(COMMIT))
    second = f"{ROLLBACK_READ}, read 2"

    held(at.takes(second, read_reply(BASE)).run(), read=second)


def test_the_hold_is_on_the_try_that_reported_the_commit():
    second = try_name(ROLLBACK_READ, 2)
    at = back_due().takes(ROLLBACK_READ, read_reply(None))

    held(at.takes(second, read_reply(BASE)).run(), read=second)


def test_past_the_limit_a_read_already_asked_is_waited_for_and_no_new_one_is_asked():
    at = back_due().takes(ROLLBACK_READ, read_reply(COMMIT))
    at.past_limit = True

    stuck(at.run(), NOT_BACK_LINE, ROLLBACK_READ)


def test_once_held_the_app_thats_back_has_its_health_read_before_anything_is_written():
    call = called(health_again_due().run())

    assert (call.name, call.module) == (ROLLBACK_HEALTH, health.MODULE)
    assert health.asked(call.ask) == (DEPLOYS.health_host, DEPLOYS.health_path)
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_until_the_hold_is_in_the_record_nothing_is_written_on_github():
    at = hold_due()

    assert at.run() == at.run()
    assert at.run().outcome is Outcome.HELD


def test_a_healthy_app_thats_back_gives_the_revert():
    call = called(health_again_due().takes(ROLLBACK_HEALTH, health_reply()).run())

    assert (call.name, call.module) == (REVERT, GITHUB)
    assert revert_call.asked(call.ask).before == BASE


READS = {
    "running": (rollback_due, RUNNING, lambda by: read_reply(COMMIT, by=by)),
    "deploy": (deploy_due, ROLLBACK_DEPLOY, lambda by: deploy_reply(by=by)),
    "read": (back_due, ROLLBACK_READ, lambda by: read_reply(BASE, by=by)),
    "health": (health_again_due, ROLLBACK_HEALTH, lambda by: health_reply(by=by)),
}


@pytest.mark.parametrize(("due", "name", "reply"), READS.values(), ids=READS.keys())
def test_a_persons_reply_raises(due, name, reply):
    due().reply(name, reply(WARDEN), stood_in_for="module").raised(NotByTheModuleError)


@pytest.mark.parametrize(("due", "name", "reply"), READS.values(), ids=READS.keys())
def test_an_unreadable_reply_raises(due, name, reply):
    due().reply(name, Reply(by=MODULE_ACTOR, data="not a reply")).raised(CouldntCheckError)


@pytest.mark.parametrize(
    "reply",
    [
        deploy_reply(acted_on=()),
        deploy_reply(acted_on=("member-2",)),
        deploy_reply(DEPLOY_REFUSED, acted_on=(MEMBER,)),
        deploy_reply(NOT_DEPLOYED, acted_on=(MEMBER,)),
    ],
    ids=["started, nothing", "started, another", "refused, the member", "couldn't, the member"],
)
def test_a_deploy_reply_that_acted_on_anything_but_its_answer_says_raises(reply):
    deploy_due().reply(ROLLBACK_DEPLOY, reply).raised(ActedOnError)
