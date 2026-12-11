"""Rule 21, the branch deleter's part: a second run does no harm.

A branch already gone is the delete's goal held. `updateRefs` is sent once in a run, never again;
a refusal, or an outcome that isn't known, is settled by one read of the branch.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_delete_answers import BranchDelete

UNKNOWN = {
    "no answer": OSError("the network went away"),
    "a 5xx": Reply(500, b"{}"),
    "a gateway error": Reply(502, b"{}"),
    "not JSON": Reply(200, b"not JSON"),
    "no data": Reply(200, b"{}"),
    "an empty update": Reply(200, b'{"data": {"updateRefs": null}}'),
    "an undocumented status": Reply(204, b""),
    "an update and errors": Reply(
        200, b'{"data": {"updateRefs": {"clientMutationId": null}}, "errors": [{"type": "X"}]}'
    ),
}


def unknown_outcome(case, a_delete, github, deleter, deleter_failing_update):
    """Deletes the branch with `updateRefs`'s outcome unknown, as `case` makes it."""
    failure = UNKNOWN[case]
    if isinstance(failure, Exception):
        a_delete.ready(github)
        return deleter_failing_update(failure).delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    a_delete.ready(github, failure)
    return deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)


def test_rule_21_the_whole_delete_run_twice_finds_the_branch_already_gone(
    deleter, github, a_delete
):
    a_delete.ready(github)
    first = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    a_delete.ready(github, a_delete.errors("NOT_FOUND"))
    second = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert first.answer is BranchDelete.DELETED
    assert second.answer is BranchDelete.ALREADY_GONE


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_then_gone_is_already_gone(
    deleter, github, a_delete, deleter_failing_update, case
):
    answer = unknown_outcome(case, a_delete, github, deleter, deleter_failing_update)
    assert answer.answer is BranchDelete.ALREADY_GONE
    assert len(a_delete.updates(github)) == 1


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_then_sds_commit_is_couldnt_check(
    deleter, github, a_delete, deleter_failing_update, case
):
    a_delete.on_head(github, a_delete.COMMIT)
    answer = unknown_outcome(case, a_delete, github, deleter, deleter_failing_update)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert "wasn't sent again" in answer.reason
    assert len(a_delete.updates(github)) == 1


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_then_another_head_is_left(
    deleter, github, a_delete, deleter_failing_update, case
):
    a_delete.on_head(github, a_delete.THEIRS)
    answer = unknown_outcome(case, a_delete, github, deleter, deleter_failing_update)
    assert (answer.answer, answer.head) == (BranchDelete.LEFT, a_delete.THEIRS)
    assert len(a_delete.updates(github)) == 1


@pytest.mark.parametrize("read", [Reply(500, b"{}"), Reply(200, b"[]")], ids=["a 5xx", "a list"])
@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_the_read_cant_settle_is_couldnt_check(
    deleter, github, a_delete, deleter_failing_update, case, read
):
    github.on(a_delete.READ_REF, read)
    answer = unknown_outcome(case, a_delete, github, deleter, deleter_failing_update)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert "wasn't sent again" in answer.reason
    assert len(a_delete.updates(github)) == 1


def test_rule_21_a_refusal_is_settled_by_one_read_and_nothing_more(deleter, github, a_delete):
    a_delete.ready(github, a_delete.errors("UNPROCESSABLE"))
    a_delete.on_head(github, a_delete.THEIRS)
    deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert a_delete.methods(github) == [
        ("POST", "/graphql"),
        ("POST", "/graphql"),
        ("GET", a_delete.READ_REF),
    ]
