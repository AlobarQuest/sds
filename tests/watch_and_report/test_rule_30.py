"""Rule 30: everything that arrives from outside SDS is checked before it's used. A reply that
doesn't match what was asked, can't be read, or isn't by the module itself is refused, as Release's
are: a delete's, a running-commit read's, a health read's, and each of the rollback's alike."""

import pytest

from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.revert_writer import Rollback
from sds.modules.health import call as health
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.watch_and_report.app_back import (
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
)
from sds.watch_and_report.calls import CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.watch_and_report.conftest import (
    BASE,
    COMMIT,
    DEPLOYS,
    MODULE_ACTOR,
    OTHER,
    OTHER_WORK,
    PASSED,
    ROLLBACK,
    WORK,
    AtWatch,
    back_due,
    branch,
    checks_due,
    checks_reply,
    delete_reply,
    deploy_due,
    deploy_reply,
    health_again_due,
    health_due,
    health_reply,
    put_due,
    put_reply,
    read_reply,
    revert_due,
    revert_reply,
    rollback_due,
    the_reverts_branch,
)

DELETE = asked_to_delete(branch(1), COMMIT)
WARDEN = Actor(ActorKind.WARDEN, "the Warden")


@pytest.mark.parametrize(
    "reply",
    [
        delete_reply(branch(2), COMMIT, BranchDelete.ALREADY_GONE),
        delete_reply(branch(1), OTHER, BranchDelete.ALREADY_GONE),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another branch", "another commit", "not a reply"],
)
def test_rule_30_a_delete_reply_that_doesnt_match_the_ask_is_refused(reply):
    at = AtWatch().reply(DELETE, reply)

    at.raised(CouldntCheckError)


@pytest.mark.parametrize(
    "reply",
    [
        read_reply(COMMIT, host="app-b.example.com"),
        read_reply(COMMIT, path="/other"),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another host", "another path", "not a reply"],
)
def test_rule_30_a_read_reply_that_doesnt_match_the_ask_is_refused(reply):
    at = AtWatch(deployed=True, part=DEPLOYS)
    at.reply(DELETE, delete_reply(branch(1), COMMIT, BranchDelete.DELETED)).reply(READ, reply)

    at.raised(CouldntCheckError)


def test_rule_30_a_reply_a_person_gave_in_the_modules_place_is_refused():
    reply = delete_reply(branch(1), COMMIT, BranchDelete.DELETED, by=WARDEN)
    at = AtWatch().reply(DELETE, reply, stood_in_for="GitHub")

    at.raised(NotByTheModuleError)


@pytest.mark.parametrize(
    "reply",
    [
        health_reply(PASSED, host="app-b.example.com"),
        health_reply(PASSED, path="/other"),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another host", "another path", "not a reply"],
)
def test_rule_30_a_health_reply_that_doesnt_match_the_ask_is_refused(reply):
    health_due().reply(HEALTH, reply).raised(CouldntCheckError)


def test_rule_30_a_health_reply_a_person_gave_in_the_modules_place_is_refused():
    reply = health_reply(PASSED, by=WARDEN)

    health_due().reply(HEALTH, reply, stood_in_for=health.MODULE).raised(NotByTheModuleError)


def _deploy_started(app=DEPLOYS.app, commit=BASE):
    answer = DeployAnswer(Deploy.STARTED, resource=app, commit=commit)
    return deploy_reply(answer, app=app, commit=commit)


def _revert_of(work=WORK, merged=COMMIT, before=BASE, branch=ROLLBACK.branch):
    return revert_reply(rollback=Rollback(work, merged, before, branch))


# Each of the rollback's calls, and replies of its own shape about something it didn't ask.
MISMATCHED = {
    "running, another host": (rollback_due, RUNNING, read_reply(COMMIT, host="app-b.example.com")),
    "deploy, another app": (deploy_due, ROLLBACK_DEPLOY, _deploy_started(app="app-b-web")),
    "deploy, another commit": (deploy_due, ROLLBACK_DEPLOY, _deploy_started(commit=OTHER)),
    "read, another path": (back_due, ROLLBACK_READ, read_reply(BASE, path="/other")),
    "health, another path": (health_again_due, ROLLBACK_HEALTH, health_reply(path="/other")),
    "revert, another work": (revert_due, REVERT, _revert_of(work=OTHER_WORK)),
    "revert, another merged commit": (revert_due, REVERT, _revert_of(merged=OTHER)),
    "revert, another before": (revert_due, REVERT, _revert_of(before=OTHER)),
    "revert, another branch": (revert_due, REVERT, _revert_of(branch=the_reverts_branch(2))),
    "checks, another commit": (checks_due, CHECKS, checks_reply(commit=OTHER)),
    "put, another commit": (put_due, PUT, put_reply(candidate=OTHER)),
    "put, another verified commit": (put_due, PUT, put_reply(verified=OTHER)),
}
STEPS = {name: (due, name) for due, name, _ in MISMATCHED.values()}


@pytest.mark.parametrize(("due", "name", "reply"), MISMATCHED.values(), ids=MISMATCHED.keys())
def test_rule_30_a_rollbacks_reply_that_doesnt_match_the_ask_is_refused(due, name, reply):
    due().reply(name, reply).raised(CouldntCheckError)


@pytest.mark.parametrize(("due", "name"), STEPS.values(), ids=STEPS.keys())
@pytest.mark.parametrize("data", ['{"answer":"done"}', "not a reply"], ids=["keys", "no reply"])
def test_rule_30_a_rollbacks_reply_that_isnt_its_calls_shape_is_refused(due, name, data):
    due().reply(name, Reply(by=MODULE_ACTOR, data=data)).raised(CouldntCheckError)
