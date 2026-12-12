"""Rule 21: work never waits silently, and a retry is always safe. A step run again before a reply
gives the same call; after the reply, it asks nothing new. The module's own couldn't check is asked
again up to `this_round.TRIES` tries, and then couldn't check is raised, never a done line (build
quality 2). The rollback's call, and the revert's head read, deploy, and read after it, are each the
same on every step before its reply, and after each reply, a step asks nothing again: it gives the
next call, the same hold, or raises the same error."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.revert_answers import Why
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import REVERT, RevertRefusedError
from sds.watch_and_report.revert_deploy import (
    REVERT_DEPLOY,
    REVERT_HEAD,
    REVERT_READ,
    RevertDeployRefusedError,
    RevertHeadMovedError,
)
from tests.watch_and_report.conftest import (
    COMMIT,
    COULDNT,
    DEPLOY_REFUSED,
    DEPLOYS,
    FAILED,
    HEAD_MOVED,
    NOT_DEPLOYED,
    NOT_REVERTED,
    REVERT_COMMIT,
    WRITTEN,
    AtWatch,
    branch,
    called,
    delete_reply,
    deploy_due,
    deploy_reply,
    head_reply,
    health_due,
    health_reply,
    held,
    read_reply,
    refused,
    revert_due,
    revert_read_due,
    revert_reply,
)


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


def test_rule_21_a_step_run_again_before_the_rollbacks_reply_gives_the_same_call():
    at = revert_due()

    first, again = at.run(), at.run()

    assert first == again
    assert called(first).name == REVERT


def test_rule_21_after_the_rollbacks_refusal_a_step_run_again_asks_nothing_and_raises_the_same():
    at = revert_due().reply(REVERT, revert_reply(refused(Why.BRANCH_MOVED)))

    first, again = at.raised(RevertRefusedError), at.raised(RevertRefusedError)

    assert str(first) == str(again)
    assert first.__dict__ == again.__dict__


def _head_due():
    return revert_due().reply(REVERT, revert_reply(WRITTEN))


@pytest.mark.parametrize(
    ("due", "name"),
    [(_head_due, REVERT_HEAD), (deploy_due, REVERT_DEPLOY), (revert_read_due, REVERT_READ)],
    ids=["head", "deploy", "read"],
)
def test_rule_21_a_step_run_again_before_the_reverts_reply_gives_the_same_call(due, name):
    at = due()

    first, again = at.run(), at.run()

    assert first == again
    assert called(first).name == name


@pytest.mark.parametrize(
    ("due", "name", "reply", "next_name"),
    [
        (_head_due, REVERT_HEAD, head_reply(), REVERT_DEPLOY),
        (deploy_due, REVERT_DEPLOY, deploy_reply(), REVERT_READ),
        (revert_read_due, REVERT_READ, read_reply(COMMIT), f"{REVERT_READ}, read 2"),
    ],
    ids=["head", "deploy", "read"],
)
def test_rule_21_after_each_reverts_reply_a_step_run_again_gives_only_the_next_call(
    due, name, reply, next_name
):
    at = due().reply(name, reply)

    first, again = at.run(), at.run()

    assert first == again
    assert called(first).name == next_name


@pytest.mark.parametrize(
    ("at", "kind"),
    [
        (lambda: _head_due().reply(REVERT_HEAD, head_reply(HEAD_MOVED)), RevertHeadMovedError),
        (
            lambda: deploy_due().reply(REVERT_DEPLOY, deploy_reply(DEPLOY_REFUSED)),
            RevertDeployRefusedError,
        ),
    ],
    ids=["head moved", "deploy refused"],
)
def test_rule_21_after_the_reverts_last_reply_a_step_run_again_raises_the_same(at, kind):
    work = at()

    first, again = work.raised(kind), work.raised(kind)

    assert str(first) == str(again)
    assert first.__dict__ == again.__dict__


def test_rule_21_once_the_revert_is_live_a_step_run_again_gives_the_same_hold():
    at = revert_read_due().reply(REVERT_READ, read_reply(REVERT_COMMIT))

    first, again = at.run(), at.run()

    assert first == again
    held(first)


def test_rule_21_the_reverts_deploy_is_asked_again_up_to_the_tries_then_couldnt_check():
    at = deploy_due()
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, deploy_reply(NOT_DEPLOYED))

    assert asked == [try_name(REVERT_DEPLOY, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)


def test_rule_21_the_rollback_is_asked_again_up_to_the_tries_then_couldnt_check_is_raised():
    at = revert_due()
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, revert_reply(NOT_REVERTED))

    assert asked == [try_name(REVERT, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)
