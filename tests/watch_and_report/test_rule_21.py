"""Rule 21: work never waits silently, and a retry is always safe. A step run again before a reply
gives the same call; after the reply, it asks nothing new. The module's own couldn't check is asked
again up to `this_round.TRIES` tries, and then couldn't check is raised, never a done line (build
quality 2). Each call of the rollback's is the same on every step before its reply, and after it a
step gives only the next call, or the same hold; what gives it out as stuck is
`stuck/test_rule_21.py`'s."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.app_back import (
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
)
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.watch_and_report.conftest import (
    CHECKS_NOT_DONE,
    COMMIT,
    COULDNT,
    DEPLOYS,
    FAILED,
    NOT_DEPLOYED,
    PASSED,
    REVERT_COMMIT,
    AtWatch,
    back_due,
    branch,
    called,
    checks_due,
    checks_reply,
    delete_reply,
    deploy_due,
    deploy_reply,
    followed,
    health_again_due,
    health_due,
    health_reply,
    held,
    hold_due,
    read_reply,
    revert_due,
    revert_reply,
    rollback_due,
    the_reverts_branch,
)


def _all_followed():
    """The default branch holds the revert, and the revert's branch is deleted."""
    at = followed()
    name = asked_to_delete(the_reverts_branch(), REVERT_COMMIT)
    deleted = delete_reply(the_reverts_branch(), REVERT_COMMIT, BranchDelete.DELETED)
    return at.takes(name, deleted)


def test_rule_21_a_step_run_again_before_the_reply_gives_the_same_call():
    at = AtWatch()

    assert at.run() == at.run()


def test_rule_21_after_the_reply_in_the_round_nothing_new_is_asked():
    at = AtWatch()
    name = asked_to_delete(branch(1), COMMIT)
    at.reply(name, delete_reply(branch(1), COMMIT, BranchDelete.DELETED))

    returned = at.run()

    assert returned.outcome is Outcome.DONE
    assert returned.call is None


def test_rule_21_the_delete_is_asked_again_up_to_the_tries_then_couldnt_check_is_raised():
    at = AtWatch()
    name = asked_to_delete(branch(1), COMMIT)
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, delete_reply(branch(1), COMMIT, BranchDelete.COULDNT_CHECK))

    assert asked == [try_name(name, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)


def test_rule_21_the_read_is_asked_again_up_to_the_tries_then_couldnt_check_is_raised():
    at = AtWatch(deployed=True, part=DEPLOYS)
    deleted = delete_reply(branch(1), COMMIT, BranchDelete.DELETED)
    at.reply(asked_to_delete(branch(1), COMMIT), deleted)
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, read_reply(None))

    assert asked == [try_name(READ, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)


def test_rule_21_a_step_run_again_before_the_health_reply_gives_the_same_call():
    at = health_due()

    first, again = at.run(), at.run()

    assert first == again
    assert called(first).name == HEALTH


def test_rule_21_a_failed_health_read_run_again_does_no_harm():
    at = health_due(before=FAILED).reply(HEALTH, health_reply(FAILED))

    first, again = at.raised(HealthFailedError), at.raised(HealthFailedError)

    assert (first.work, first.round, first.failing_before) == (
        again.work,
        again.round,
        again.failing_before,
    )
    assert first.failing_before is True


def test_rule_21_the_health_read_is_asked_again_up_to_the_tries_then_couldnt_check_is_raised():
    at = health_due()
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, health_reply(COULDNT))

    assert asked == [try_name(HEALTH, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)


DUE = {
    "running": (rollback_due, RUNNING, read_reply(COMMIT), ROLLBACK_DEPLOY),
    "deploy": (deploy_due, ROLLBACK_DEPLOY, deploy_reply(), ROLLBACK_READ),
    "read": (back_due, ROLLBACK_READ, read_reply(COMMIT), f"{ROLLBACK_READ}, read 2"),
    "health": (health_again_due, ROLLBACK_HEALTH, health_reply(PASSED), REVERT),
    "revert": (revert_due, REVERT, revert_reply(), CHECKS),
    "checks": (checks_due, CHECKS, checks_reply(), PUT),
    "checks not done": (
        checks_due,
        CHECKS,
        checks_reply(CHECKS_NOT_DONE),
        f"{CHECKS}, read 2",
    ),
}


@pytest.mark.parametrize(("due", "name", "reply", "next_name"), DUE.values(), ids=DUE.keys())
def test_rule_21_a_step_of_the_rollback_run_again_gives_the_same_call(due, name, reply, next_name):
    """Before its reply, and after it, when it gives only the next call."""
    at = due()
    first, again = at.run(), at.run()
    assert first == again
    assert called(first).name == name

    at.takes(name, reply)

    first, again = at.run(), at.run()
    assert first == again
    assert called(first).name == next_name


@pytest.mark.parametrize("due", [hold_due, _all_followed], ids=["the app is back", "followed"])
def test_rule_21_once_there_a_step_run_again_gives_the_same_hold(due):
    at = due()

    first, again = at.run(), at.run()

    assert first == again
    held(first)


def test_rule_21_the_rollbacks_deploy_is_asked_again_up_to_the_tries_then_couldnt_check():
    at = deploy_due()
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.takes(call.name, deploy_reply(NOT_DEPLOYED))

    assert asked == [try_name(ROLLBACK_DEPLOY, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)
