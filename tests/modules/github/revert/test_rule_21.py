"""Rule 21, the revert writer's part: a second run does no harm.

A head that's already a revert commit of the tree before the merge, on the merged commit, is the
rollback's goal held, and nothing is written. `updateRefs` is sent once in a run, never again; a
refusal, or an outcome that isn't known, is settled by one read of the default branch.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.revert_answers import Revert, Why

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


def unknown_outcome(case, a_revert, github, writer, writer_failing_update, *heads):
    """Rolls back with `updateRefs`'s outcome unknown, as `case` makes it, and the default branch's
    `heads` in turn: each a commit, or a reply to the branch's read."""
    failure = UNKNOWN[case]
    if isinstance(failure, Exception):
        a_revert.ready(github, *heads)
        used = writer_failing_update(failure)
    else:
        a_revert.ready(github, *heads, update=failure)
        used = writer
    return used.roll_back(a_revert.WORK, a_revert.MERGED, a_revert.BEFORE)


def test_rule_21_the_whole_rollback_run_twice_finds_it_already_there(roll_back, github, a_revert):
    a_revert.ready(github)
    first = roll_back()
    a_revert.ready(github, a_revert.REVERT)
    a_revert.on_revert(github)
    written = len(a_revert.writes(github))
    second = roll_back()
    assert (first.answer, first.commit) == (Revert.DONE, a_revert.REVERT)
    assert (second.answer, second.commit) == (Revert.ALREADY_THERE, a_revert.REVERT)
    assert len(a_revert.writes(github)) == written == 2


def test_rule_21_a_head_written_by_another_run_is_already_there(roll_back, github, a_revert):
    a_revert.ready(github, a_revert.THEIRS)
    a_revert.on_revert(github, a_revert.THEIRS)
    answer = roll_back()
    assert (answer.answer, answer.commit) == (Revert.ALREADY_THERE, a_revert.THEIRS)
    assert answer.tree is None
    assert a_revert.writes(github) == []


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_then_the_revert_is_done(
    writer, github, a_revert, writer_failing_update, case
):
    answer = unknown_outcome(
        case, a_revert, github, writer, writer_failing_update, a_revert.MERGED, a_revert.REVERT
    )
    assert (answer.answer, answer.commit, answer.tree) == (
        Revert.DONE,
        a_revert.REVERT,
        a_revert.TREE,
    )
    assert len(a_revert.updates(github)) == 1
    assert len(a_revert.creates(github)) == 1


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_then_the_merged_commit_is_couldnt_check(
    writer, github, a_revert, writer_failing_update, case
):
    answer = unknown_outcome(case, a_revert, github, writer, writer_failing_update)
    assert answer.answer is Revert.COULDNT_CHECK
    assert "wasn't sent again" in answer.reason
    assert len(a_revert.updates(github)) == 1


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_then_another_head_is_refused_as_moved(
    writer, github, a_revert, writer_failing_update, case
):
    a_revert.on_revert(github, a_revert.THEIRS, a_revert.TREE, a_revert.WORKS_COMMIT)
    answer = unknown_outcome(
        case, a_revert, github, writer, writer_failing_update, a_revert.MERGED, a_revert.THEIRS
    )
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.BRANCH_MOVED)
    assert len(a_revert.updates(github)) == 1


@pytest.mark.parametrize("read", [Reply(500, b"{}"), Reply(200, b"[]")], ids=["a 5xx", "a list"])
@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_the_read_cant_settle_is_couldnt_check(
    writer, github, a_revert, writer_failing_update, case, read
):
    answer = unknown_outcome(
        case, a_revert, github, writer, writer_failing_update, a_revert.MERGED, read
    )
    assert answer.answer is Revert.COULDNT_CHECK
    assert "wasn't sent again" in answer.reason
    assert len(a_revert.updates(github)) == 1


def test_rule_21_a_refusal_with_the_merged_commit_still_there_is_githubs(
    roll_back, github, a_revert
):
    a_revert.ready(github, a_revert.MERGED, a_revert.MERGED, update=a_revert.errors("FORBIDDEN"))
    answer = roll_back()
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.GITHUB)
    assert len(a_revert.updates(github)) == 1


def test_rule_21_a_refusal_with_the_revert_there_is_done(roll_back, github, a_revert):
    a_revert.ready(
        github, a_revert.MERGED, a_revert.REVERT, update=a_revert.errors("UNPROCESSABLE")
    )
    answer = roll_back()
    assert (answer.answer, answer.commit) == (Revert.DONE, a_revert.REVERT)


def test_rule_21_a_refusal_is_settled_by_one_read_and_nothing_more(roll_back, github, a_revert):
    a_revert.ready(github, a_revert.MERGED, a_revert.MERGED, update=a_revert.errors("FORBIDDEN"))
    roll_back()
    assert a_revert.methods(github)[-3:] == [
        ("POST", a_revert.COMMITS),
        ("POST", "/graphql"),
        ("GET", a_revert.READ_REF),
    ]
