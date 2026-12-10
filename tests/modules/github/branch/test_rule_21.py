"""Rule 21, the branch writer's part: a second run does no harm.

A branch that already holds the round's tree, on the base as its one parent, is already there; one
that holds anything else is taken, and is refused. The reference request is sent once, never again,
and an outcome that isn't known is settled by reading the branch.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_answers import BranchWrite, Why


def test_rule_21_a_second_run_finds_the_round_already_there(write_round, github, a_round):
    a_round.ready(github, ref=a_round.refused(422))
    a_round.on_head(github, a_round.THEIRS, a_round.TREE, a_round.BASE)
    answer = write_round()
    assert (answer.answer, answer.commit) == (BranchWrite.ALREADY_THERE, a_round.THEIRS)
    assert len(a_round.ref_requests(github)) == 1


def test_rule_21_a_second_run_reads_the_branch_after_the_reference_and_sends_nothing_more(
    write_round, github, a_round
):
    a_round.ready(github, ref=a_round.refused(422))
    a_round.on_head(github, a_round.THEIRS, a_round.TREE, a_round.BASE)
    write_round()
    after = a_round.methods(github)[a_round.methods(github).index(("POST", a_round.REFS)) + 1 :]
    assert after == [("GET", a_round.READ_REF), ("GET", f"{a_round.GIT}/commits/{a_round.THEIRS}")]


@pytest.mark.parametrize(
    ("tree", "parents"),
    [
        ("4" * 40, ("a" * 40,)),
        ("2" * 40, ("5" * 40,)),
        ("2" * 40, ()),
        ("2" * 40, ("a" * 40, "5" * 40)),
    ],
    ids=["another tree", "another parent", "no parent", "two parents"],
)
def test_rule_21_a_branch_that_holds_anything_else_is_taken(
    write_round, github, a_round, tree, parents
):
    a_round.ready(github, ref=a_round.refused(422))
    a_round.on_head(github, a_round.THEIRS, tree, *parents)
    answer = write_round()
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.TAKEN)
    assert answer.githubs_reason is None
    assert len(a_round.ref_requests(github)) == 1


def test_rule_21_a_refusal_with_no_branch_is_githubs_own(write_round, github, a_round):
    a_round.ready(github, ref=a_round.refused(422, "Reference update failed"))
    answer = write_round()
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.GITHUB)
    assert answer.githubs_reason == "Reference update failed"
    assert answer.reason == "GitHub answered 422: Reference update failed"


def test_rule_21_a_refusal_whose_branch_cant_be_read_is_githubs_with_the_reason(
    write_round, github, a_round
):
    a_round.ready(github, ref=a_round.refused(422))
    github.on(a_round.READ_REF, Reply(500, b"{}"))
    answer = write_round()
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.GITHUB)
    assert "couldn't be checked" in answer.reason


UNKNOWN = {
    "no answer": OSError("the network went away"),
    "a 5xx": Reply(500, b"{}"),
    "a gateway error": Reply(502, b"{}"),
    "a reply of the wrong shape": Reply(201, b'{"ref": "refs/heads/other"}'),
    "an undocumented status": Reply(200, b"{}"),
}


def unknown_outcome(case, a_round, github, write_round, writer_failing_ref):
    """Writes the round with the reference request's outcome unknown, as `case` makes it."""
    failure = UNKNOWN[case]
    if isinstance(failure, Exception):
        a_round.ready(github)
        return write_round(writer=writer_failing_ref(failure))
    a_round.ready(github, ref=failure)
    return write_round()


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_settled_as_the_rounds_is_already_there(
    write_round, github, a_round, writer_failing_ref, case
):
    a_round.on_head(github, a_round.COMMIT, a_round.TREE, a_round.BASE)
    answer = unknown_outcome(case, a_round, github, write_round, writer_failing_ref)
    assert (answer.answer, answer.commit) == (BranchWrite.ALREADY_THERE, a_round.COMMIT)
    assert len(a_round.ref_requests(github)) == 1


@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_settled_as_anothers_is_taken(
    write_round, github, a_round, writer_failing_ref, case
):
    a_round.on_head(github, a_round.THEIRS, a_round.OTHER_TREE, a_round.BASE)
    answer = unknown_outcome(case, a_round, github, write_round, writer_failing_ref)
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.TAKEN)
    assert len(a_round.ref_requests(github)) == 1


@pytest.mark.parametrize("read", [None, Reply(500, b"{}"), Reply(200, b"[]")], ids=str)
@pytest.mark.parametrize("case", UNKNOWN)
def test_rule_21_an_unknown_outcome_the_read_cant_settle_is_couldnt_check(
    write_round, github, a_round, writer_failing_ref, case, read
):
    if read is not None:
        github.on(a_round.READ_REF, read)
    answer = unknown_outcome(case, a_round, github, write_round, writer_failing_ref)
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert "wasn't sent again" in answer.reason
    assert len(a_round.ref_requests(github)) == 1


def test_rule_21_the_whole_write_run_twice_makes_one_branch(write_round, github, a_round):
    a_round.ready(github)
    first = write_round()
    a_round.ready(github, ref=a_round.refused(422))
    a_round.on_head(github, a_round.COMMIT, a_round.TREE, a_round.BASE)
    second = write_round()
    assert (first.answer, first.commit) == (BranchWrite.DONE, a_round.COMMIT)
    assert (second.answer, second.commit) == (BranchWrite.ALREADY_THERE, a_round.COMMIT)
