"""The revert writer's rollback: what it reads, what it writes, and each answer it gives."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.revert_answers import Revert, Why
from sds.modules.github.revert_writer import (
    CREATE_REFUSED,
    IS_THE_DEFAULT,
    NO_DEFAULT_BRANCH,
    NOT_THE_MERGE,
    SAID_ISNT_THERE,
)
from tests.modules.github.revert.conftest import MERGED, MERGED_TREE, TREE, WORKS_COMMIT


def test_a_head_at_the_merged_commit_is_rolled_back_to_the_files_before_it(
    roll_back, github, a_revert
):
    a_revert.ready(github)
    answer = roll_back()
    assert (answer.answer, answer.commit, answer.tree) == (
        Revert.DONE,
        a_revert.REVERT,
        a_revert.TREE,
    )
    assert answer.reason == ""


def test_the_revert_commit_holds_the_tree_before_the_merge_on_the_merged_commit(
    roll_back, github, a_revert
):
    a_revert.ready(github)
    roll_back()
    [created] = a_revert.creates(github)
    assert created["tree"] == a_revert.TREE
    assert created["parents"] == [a_revert.MERGED]
    assert set(created) == {"message", "tree", "parents"}
    assert a_revert.MERGED in created["message"]
    assert a_revert.WORK in created["message"]


def test_the_revert_is_written_on_its_own_new_branch_and_the_default_branch_isnt_moved(
    roll_back, github, a_revert
):
    a_revert.ready(github)
    roll_back()
    [update] = a_revert.updates(github)
    assert update["variables"]["input"] == {
        "repositoryId": a_revert.REPOSITORY_ID,
        "refUpdates": [
            {
                "name": f"refs/heads/{a_revert.BRANCH}",
                "beforeOid": "0" * 40,
                "afterOid": a_revert.REVERT,
                "force": False,
            }
        ],
    }


def test_a_rollback_reads_then_writes_in_order(roll_back, github, a_revert):
    a_revert.ready(github)
    roll_back()
    assert a_revert.methods(github) == [
        ("POST", "/graphql"),
        ("GET", f"{a_revert.COMMITS}/{a_revert.MERGED}"),
        ("GET", f"{a_revert.COMMITS}/{a_revert.BEFORE}"),
        ("GET", a_revert.READ_BRANCH),
        ("GET", a_revert.READ_REF),
        ("POST", a_revert.COMMITS),
        ("POST", "/graphql"),
    ]


def test_a_default_branch_that_moved_is_refused_with_no_write(roll_back, github, a_revert):
    a_revert.ready(github, default=a_revert.THEIRS)
    answer = roll_back()
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.BRANCH_MOVED)
    assert a_revert.THEIRS in answer.reason
    assert a_revert.writes(github) == []


OTHER_COMMITS = {
    "another tree": (MERGED_TREE, MERGED),
    "another parent": (TREE, WORKS_COMMIT),
    "two parents": (TREE, MERGED, WORKS_COMMIT),
}


@pytest.mark.parametrize("held", OTHER_COMMITS.values(), ids=OTHER_COMMITS.keys())
def test_a_branch_that_holds_anything_but_the_revert_is_taken_with_no_write(
    roll_back, github, a_revert, held
):
    a_revert.ready(github, a_revert.THEIRS)
    a_revert.on_revert(github, a_revert.THEIRS, *held)
    answer = roll_back()
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.TAKEN)
    assert a_revert.writes(github) == []


def test_a_default_branch_of_the_rollbacks_own_name_is_never_written(roll_back, github, a_revert):
    a_revert.ready(github, repository=a_revert.repository(default_branch=a_revert.BRANCH))
    answer = roll_back()
    assert (answer.answer, answer.reason) == (Revert.COULDNT_CHECK, IS_THE_DEFAULT)
    assert a_revert.writes(github) == []


def test_a_merged_commit_whose_first_parent_isnt_before_is_refused_with_no_write(
    roll_back, github, a_revert
):
    merged = a_revert.commit(
        a_revert.MERGED, a_revert.MERGED_TREE, a_revert.WORKS_COMMIT, a_revert.BEFORE
    )
    a_revert.ready(github, merged=merged)
    answer = roll_back()
    assert (answer.answer, answer.why, answer.reason) == (
        Revert.REFUSED,
        Why.NOT_THE_MERGE,
        NOT_THE_MERGE,
    )
    assert a_revert.writes(github) == []


def test_a_merged_commit_with_no_parent_is_refused_with_no_write(roll_back, github, a_revert):
    a_revert.ready(github, merged=a_revert.commit(a_revert.MERGED, a_revert.MERGED_TREE))
    answer = roll_back()
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.NOT_THE_MERGE)
    assert a_revert.writes(github) == []


def test_a_repository_with_no_default_branch_is_couldnt_check(roll_back, github, a_revert):
    a_revert.ready(github, repository=a_revert.repository(default_branch=None))
    answer = roll_back()
    assert (answer.answer, answer.reason) == (Revert.COULDNT_CHECK, NO_DEFAULT_BRANCH)
    assert a_revert.methods(github) == [("POST", "/graphql")]


def test_githubs_refusal_of_the_commit_is_refused_githubs_with_no_branch(
    roll_back, github, a_revert
):
    refusal = Reply(403, b'{"message": "Resource not accessible by integration"}')
    a_revert.ready(github, created=refusal)
    answer = roll_back()
    assert (answer.answer, answer.why, answer.reason) == (
        Revert.REFUSED,
        Why.GITHUB,
        CREATE_REFUSED,
    )
    assert answer.githubs_reason == "Resource not accessible by integration"
    assert a_revert.updates(github) == []


def test_githubs_refusal_of_the_branch_holds_githubs_reason_never_its_body(
    roll_back, github, a_revert
):
    refusal = a_revert.errors("UNPROCESSABLE", message="Protected branch update failed")
    a_revert.ready(github, update=refusal)
    answer = roll_back()
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.GITHUB)
    assert answer.githubs_reason == "Protected branch update failed"
    assert "Protected" not in answer.reason
    assert "UNPROCESSABLE" not in repr(answer)


def test_a_rest_refusal_of_the_branch_holds_githubs_message(roll_back, github, a_revert):
    refusal = Reply(403, b'{"message": "Must have admin rights to Repository."}')
    a_revert.ready(github, update=refusal)
    answer = roll_back()
    assert (answer.answer, answer.why) == (Revert.REFUSED, Why.GITHUB)
    assert answer.githubs_reason == "Must have admin rights to Repository."


def test_githubs_message_of_another_shape_is_left_out(roll_back, github, a_revert):
    refusal = a_revert.errors("UNPROCESSABLE", message="line one\nline two")
    a_revert.ready(github, update=refusal)
    answer = roll_back()
    assert (answer.answer, answer.why, answer.githubs_reason) == (
        Revert.REFUSED,
        Why.GITHUB,
        None,
    )


def test_the_answer_is_never_read_as_true_or_false(roll_back, github, a_revert):
    a_revert.ready(github)
    answer = roll_back()
    for value in (answer, answer.answer):
        try:
            bool(value)
        except TypeError:
            continue
        raise AssertionError("a rollback's answer was read as true or false")


def test_githubs_first_plain_message_is_kept_when_an_earlier_one_isnt(roll_back, github, a_revert):
    refusal = a_revert.errors("UNPROCESSABLE", "FORBIDDEN", message="x")
    refusal["errors"][0]["message"] = "line one\nline two"
    refusal["errors"][1]["message"] = "Protected branch update failed"
    a_revert.ready(github, update=refusal)
    answer = roll_back()
    assert answer.githubs_reason == "Protected branch update failed"


def test_a_create_github_says_has_no_branch_is_said_so(roll_back, github, a_revert):
    a_revert.ready(github, update=a_revert.errors("NOT_FOUND"))
    answer = roll_back()
    assert (answer.answer, answer.why, answer.reason) == (
        Revert.REFUSED,
        Why.GITHUB,
        SAID_ISNT_THERE,
    )
