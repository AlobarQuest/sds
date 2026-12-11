"""D-153: the round branches SDS left are every one the record names with no kept, module-made,
readable reply that says it was deleted or was already gone. Left, couldn't check, never asked, a
person's reply, and a reply that can't be read are each left, and reading them never raises."""

from dataclasses import replace

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.this_round import try_name
from sds.watch_and_report.branches import branches_left
from tests.watch_and_report.conftest import (
    COMMIT,
    EARLIER_BASE,
    EARLIER_COMMIT,
    HEAD,
    AtWatch,
    branch,
    candidate,
    delete_reply,
)

WARDEN = Actor(ActorKind.WARDEN, "a-warden-the-area-makes-up")


def left(at):
    return [each.branch for each in branches_left(at.given())]


def delete_of(round=1, commit=COMMIT, number=1):
    return try_name(asked_to_delete(branch(round), commit), number)


@pytest.mark.parametrize("answer", [BranchDelete.DELETED, BranchDelete.ALREADY_GONE])
def test_a_branch_deleted_or_already_gone_isnt_left(answer):
    at = AtWatch(ended=True).reply(delete_of(), delete_reply(branch(1), COMMIT, answer))
    assert left(at) == []


def test_a_branch_whose_head_moved_is_left():
    reply = delete_reply(branch(1), COMMIT, BranchDelete.LEFT, HEAD)
    assert left(AtWatch(ended=True).reply(delete_of(), reply)) == [branch(1)]


def test_a_branch_whose_delete_couldnt_check_is_left():
    reply = delete_reply(branch(1), COMMIT, BranchDelete.COULDNT_CHECK)
    assert left(AtWatch(ended=True).reply(delete_of(), reply)) == [branch(1)]


def test_a_later_try_that_deleted_the_branch_isnt_left():
    at = AtWatch(ended=True)
    at.reply(delete_of(), delete_reply(branch(1), COMMIT, BranchDelete.COULDNT_CHECK))
    at.reply(delete_of(number=2), delete_reply(branch(1), COMMIT, BranchDelete.DELETED))
    assert left(at) == []


def test_a_branch_never_asked_is_left():
    assert left(AtWatch(ended=True)) == [branch(1)]


def test_a_reply_that_cant_be_read_is_left():
    reply = replace(
        delete_reply(branch(1), COMMIT, BranchDelete.DELETED),
        data="not a branch delete's reply",
        acted_on=(),
        deleted=(),
    )
    assert left(AtWatch(ended=True).reply(delete_of(), reply)) == [branch(1)]


def test_a_reply_about_another_branch_is_left():
    reply = delete_reply(branch(2), COMMIT, BranchDelete.DELETED)
    assert left(AtWatch(ended=True).reply(delete_of(), reply)) == [branch(1)]


def test_a_deleted_reply_that_deleted_nothing_is_left():
    reply = delete_reply(branch(1), COMMIT, BranchDelete.DELETED, acted_on=(), deleted=())
    assert left(AtWatch(ended=True).reply(delete_of(), reply)) == [branch(1)]


def test_a_persons_reply_is_left():
    reply = delete_reply(branch(1), COMMIT, BranchDelete.DELETED, by=WARDEN)
    at = AtWatch(ended=True).reply(delete_of(), reply, stood_in_for="the GitHub module")
    assert left(at) == [branch(1)]


def test_each_branch_left_is_named_in_round_order():
    at = AtWatch(made=[candidate(EARLIER_COMMIT, EARLIER_BASE), None, candidate()], ended=True)
    at.reply(
        delete_of(1, EARLIER_COMMIT),
        delete_reply(branch(1), EARLIER_COMMIT, BranchDelete.LEFT, HEAD),
    )
    assert left(at) == [branch(1), branch(3)]
