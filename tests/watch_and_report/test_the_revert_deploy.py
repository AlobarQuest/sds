"""D-154: once the rollback wrote the revert commit, Watch and report reads the default branch's
head, asks the landlord to deploy the revert commit when the head is it, and reads the commit the
app runs. A moved head and a refused deploy each raise by name; the app reporting the revert
commit gives back the hold, on the read's try that reported it; another commit gives the next read;
couldn't check is asked again, then raised."""

import pytest

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import (
    DEPLOY_TRIES_USED,
    DEPLOY_WHAT,
    HEAD_TRIES_USED,
    HELD_LINE,
    READ_WHAT,
    REVERT_DEPLOY,
    REVERT_HEAD,
    REVERT_READ,
    RevertDeployRefusedError,
    RevertHeadMovedError,
)
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    COMMIT,
    DEPLOY_REFUSED,
    DEPLOYS,
    HEAD,
    HEAD_COULDNT,
    HEAD_MOVED,
    HOST,
    MEMBER,
    MODULE_ACTOR,
    NOT_DEPLOYED,
    PATH,
    REVERT_COMMIT,
    WORK,
    WRITTEN,
    called,
    deploy_due,
    deploy_reply,
    head_reply,
    held,
    read_reply,
    revert_due,
    revert_read_due,
    revert_reply,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")


@pytest.mark.parametrize("answer", [WRITTEN, ALREADY_REVERTED], ids=["done", "already there"])
def test_the_head_read_of_the_revert_commit_comes_first(answer):
    call = called(revert_due().reply(REVERT, revert_reply(answer)).run())

    assert call.name == REVERT_HEAD
    assert (call.module, call.ask) == (GITHUB, head_call.ask(REVERT_COMMIT))


def test_a_moved_head_raises_and_asks_no_deploy():
    at = revert_due().reply(REVERT, revert_reply()).reply(REVERT_HEAD, head_reply(HEAD_MOVED))

    raised = at.raised(RevertHeadMovedError)

    assert (raised.work, raised.round, raised.commit, raised.head) == (WORK, 1, REVERT_COMMIT, HEAD)
    assert str(raised) == (
        f"{WORK}: the app failed its health check after the release in round 1, and the default "
        f"branch's head is {HEAD}, not the revert commit {REVERT_COMMIT}, so nothing was "
        "deployed; stuck work at Watch and report isn't built yet"
    )


@pytest.mark.parametrize("answer", [WRITTEN, ALREADY_REVERTED], ids=["done", "already there"])
def test_with_the_head_the_revert_the_deploy_asks_for_the_footprints_app_at_the_revert(answer):
    call = called(deploy_due(answer).run())

    assert call.name == REVERT_DEPLOY
    assert call.module == SECRET_STORE
    assert call.ask == deploy_call.ask(DEPLOYS.app, REVERT_COMMIT)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_started_gives_the_running_commit_read_of_the_revert():
    call = called(revert_read_due().run())

    assert call.name == REVERT_READ
    assert call.module == running_commit.MODULE
    assert running_commit.asked(call.ask) == (HOST, PATH)
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_refused_raises_naming_the_landlords_reason():
    at = deploy_due().reply(REVERT_DEPLOY, deploy_reply(DEPLOY_REFUSED))

    raised = at.raised(RevertDeployRefusedError)

    assert (raised.work, raised.round, raised.commit) == (WORK, 1, REVERT_COMMIT)
    assert raised.refusal is Refusal.NOT_ON_THE_LIST
    assert str(raised) == (
        f"{WORK}: the app failed its health check after the release in round 1, and the revert "
        f"commit {REVERT_COMMIT} is on the default branch, but the landlord refused its deploy "
        f"({Refusal.NOT_ON_THE_LIST.value}), so it wasn't deployed; stuck work at Watch and "
        "report isn't built yet"
    )


def test_the_deploys_couldnt_check_is_asked_again_with_the_next_tries_name():
    call = called(deploy_due().reply(REVERT_DEPLOY, deploy_reply(NOT_DEPLOYED)).run())

    assert call.name == try_name(REVERT_DEPLOY, 2)
    assert call.ask == deploy_call.ask(DEPLOYS.app, REVERT_COMMIT)


def test_after_the_deploys_last_try_couldnt_check_raises_with_its_names():
    at = deploy_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(REVERT_DEPLOY, number), deploy_reply(NOT_DEPLOYED))

    raised = at.raised(CouldntCheckError)

    assert str(raised) == (
        f"{WORK}: Watch and report couldn't check {DEPLOY_WHAT}'s reply, because "
        f"{DEPLOY_TRIES_USED}"
    )


def test_after_the_head_reads_last_try_couldnt_check_raises_with_its_names():
    at = revert_due().reply(REVERT, revert_reply())
    for number in range(1, TRIES + 1):
        at.reply(try_name(REVERT_HEAD, number), head_reply(HEAD_COULDNT))

    raised = at.raised(CouldntCheckError)

    assert str(raised) == (
        f"{WORK}: Watch and report couldn't check {head_call.WHAT}'s reply, because "
        f"{HEAD_TRIES_USED}"
    )


def test_the_read_giving_the_revert_commit_gives_back_the_hold():
    returned = revert_read_due().reply(REVERT_READ, read_reply(REVERT_COMMIT)).run()

    held(returned)
    assert returned.line == HELD_LINE


def test_another_commit_gives_read_2_and_the_revert_commit_then_the_hold_on_read_2():
    at = revert_read_due().reply(REVERT_READ, read_reply(COMMIT))

    call = called(at.run())

    assert call.name == f"{REVERT_READ}, read 2"
    held(at.reply(call.name, read_reply(REVERT_COMMIT)).run(), read=call.name)


def test_the_hold_is_on_the_try_that_reported_the_revert_commit():
    at = revert_read_due().reply(REVERT_READ, read_reply(None))
    again = try_name(REVERT_READ, 2)
    assert called(at.run()).name == again

    held(at.reply(again, read_reply(REVERT_COMMIT)).run(), read=again)


def test_after_the_reads_last_try_couldnt_check_raises():
    at = revert_read_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(REVERT_READ, number), read_reply(None))

    raised = at.raised(CouldntCheckError)

    assert READ_WHAT in str(raised)


@pytest.mark.parametrize(
    ("due", "name", "reply", "module"),
    [
        (lambda: revert_due().reply(REVERT, revert_reply()), REVERT_HEAD, head_reply, GITHUB),
        (deploy_due, REVERT_DEPLOY, deploy_reply, SECRET_STORE),
        (revert_read_due, REVERT_READ, lambda by: read_reply(REVERT_COMMIT, by=by), "running"),
    ],
    ids=["head", "deploy", "read"],
)
def test_a_persons_reply_raises(due, name, reply, module):
    due().reply(name, reply(by=WARDEN), stood_in_for=module).raised(NotByTheModuleError)


@pytest.mark.parametrize(
    ("due", "name"),
    [
        (lambda: revert_due().reply(REVERT, revert_reply()), REVERT_HEAD),
        (deploy_due, REVERT_DEPLOY),
        (revert_read_due, REVERT_READ),
    ],
    ids=["head", "deploy", "read"],
)
def test_an_unreadable_reply_raises(due, name):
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
    deploy_due().reply(REVERT_DEPLOY, reply).raised(ActedOnError)


def test_a_head_reply_that_acted_on_anything_raises():
    at = revert_due().reply(REVERT, revert_reply())

    at.reply(REVERT_HEAD, head_reply(acted_on=(MEMBER,))).raised(ActedOnError)
