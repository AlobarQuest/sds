"""Rule 30: everything that arrives from outside SDS is checked before it's used. A reply that
doesn't match what was asked, can't be read, or isn't by the module itself is refused, as Release's
are: a delete's, a running-commit read's, a health read's, a rollback's, and the revert's head
read's, deploy's, and running-commit read's alike."""

import pytest

from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.modules.github import revert_call
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.revert_writer import Rollback
from sds.modules.health import call as health
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.watch_and_report.calls import CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.watch_and_report.conftest import (
    BASE,
    COMMIT,
    DEPLOYS,
    MEMBER,
    MODULE_ACTOR,
    OTHER,
    OTHER_WORK,
    PASSED,
    REVERT_COMMIT,
    WORK,
    WRITTEN,
    AtWatch,
    branch,
    delete_reply,
    deploy_due,
    deploy_reply,
    head_reply,
    health_due,
    health_reply,
    read_reply,
    revert_due,
    revert_read_due,
    revert_reply,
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


def _rollback_reply(work=WORK, merged=COMMIT, before=BASE, answer=WRITTEN):
    """A rollback's reply, done by default, about `work`, `merged`, and `before`."""
    data = revert_call.reply(Rollback(work, merged, before), answer)
    return Reply(by=MODULE_ACTOR, data=data, acted_on=(MEMBER,))


@pytest.mark.parametrize(
    "reply",
    [
        _rollback_reply(work=OTHER_WORK),
        _rollback_reply(merged=OTHER),
        _rollback_reply(before=OTHER),
        Reply(by=MODULE_ACTOR, data='{"answer":"done"}'),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another work", "another merged commit", "another before", "not its keys", "not a reply"],
)
def test_rule_30_a_rollback_reply_that_isnt_the_writers_shape_is_refused(reply):
    revert_due().reply(REVERT, reply).raised(CouldntCheckError)


@pytest.mark.parametrize(
    "reply",
    [
        head_reply(asked=OTHER),
        Reply(by=MODULE_ACTOR, data='{"answer":"the_answer"}'),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another commit", "not its keys", "not a reply"],
)
def test_rule_30_a_head_reply_that_isnt_the_reads_shape_is_refused(reply):
    revert_due().reply(REVERT, revert_reply()).reply(REVERT_HEAD, reply).raised(CouldntCheckError)


def _started_reply(app=DEPLOYS.app, commit=REVERT_COMMIT):
    """The deploy's started, about `app` and `commit`."""
    answer = DeployAnswer(Deploy.STARTED, resource=app, commit=commit)
    return deploy_reply(answer, app=app, commit=commit)


@pytest.mark.parametrize(
    "reply",
    [
        _started_reply(app="app-b-web"),
        _started_reply(commit=OTHER),
        Reply(by=MODULE_ACTOR, data='{"answer":"started"}'),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another app", "another commit", "not its keys", "not a reply"],
)
def test_rule_30_a_deploy_reply_that_isnt_the_deploys_shape_is_refused(reply):
    deploy_due().reply(REVERT_DEPLOY, reply).raised(CouldntCheckError)


@pytest.mark.parametrize(
    "reply",
    [
        read_reply(REVERT_COMMIT, host="app-b.example.com"),
        read_reply(REVERT_COMMIT, path="/other"),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another host", "another path", "not a reply"],
)
def test_rule_30_a_revert_read_reply_that_doesnt_match_the_ask_is_refused(reply):
    revert_read_due().reply(REVERT_READ, reply).raised(CouldntCheckError)
