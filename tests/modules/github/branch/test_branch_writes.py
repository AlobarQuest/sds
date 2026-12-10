"""A round's candidate written as one commit on a new branch: the requests, their bodies, and the
answers, including GitHub's own refusals before the reference request."""

import base64

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_answers import BranchAnswer, BranchWrite, Why


def test_the_write_sends_its_requests_in_order(write_round, github, a_round):
    a_round.ready(github)
    write_round()
    assert a_round.methods(github) == [
        ("GET", a_round.READ_BASE),
        ("POST", a_round.BLOBS),
        ("POST", a_round.BLOBS),
        ("POST", a_round.TREES),
        ("POST", a_round.COMMITS),
        ("POST", a_round.REFS),
    ]


def test_the_write_is_done_with_the_new_commit(write_round, github, a_round):
    a_round.ready(github)
    answer = write_round()
    assert answer == BranchAnswer(
        f"write round 1 on {a_round.BRANCH}, from {a_round.BASE}",
        BranchWrite.DONE,
        a_round.COMMIT,
    )


def test_each_blob_holds_its_files_content_in_base64(write_round, github, a_round):
    a_round.ready(github)
    write_round()
    assert a_round.body(github, a_round.BLOBS) == [
        {"content": base64.b64encode(a_round.HELLO).decode(), "encoding": "base64"},
        {"content": "", "encoding": "base64"},
    ]


def test_the_tree_is_built_on_the_bases_tree_with_a_removed_file_as_null(
    write_round, github, a_round
):
    a_round.ready(github)
    write_round()
    assert a_round.body(github, a_round.TREES) == [
        {
            "base_tree": a_round.BASE_TREE,
            "tree": [
                {
                    "path": "src/hello.txt",
                    "mode": "100644",
                    "type": "blob",
                    "sha": a_round.HELLO_BLOB,
                },
                {"path": "bin/run", "mode": "100755", "type": "blob", "sha": a_round.EMPTY_BLOB},
                {"path": "old/notes.txt", "mode": "100644", "type": "blob", "sha": None},
            ],
        }
    ]


def test_the_commit_has_the_base_as_its_one_parent(write_round, github, a_round):
    a_round.ready(github)
    write_round()
    assert a_round.body(github, a_round.COMMITS) == [
        {"message": a_round.MESSAGE, "tree": a_round.TREE, "parents": [a_round.BASE]}
    ]


def test_the_reference_names_the_rounds_branch_and_the_new_commit(write_round, github, a_round):
    a_round.ready(github)
    write_round()
    assert a_round.body(github, a_round.REFS) == [
        {"ref": f"refs/heads/{a_round.BRANCH}", "sha": a_round.COMMIT}
    ]


def test_a_round_that_only_removes_sends_no_blob(write_round, github, a_round):
    a_round.ready(github)
    answer = write_round(changes=[a_round.CHANGES[2]])
    assert answer.answer is BranchWrite.DONE
    assert ("POST", a_round.BLOBS) not in a_round.methods(github)


@pytest.mark.parametrize("step", ["BLOBS", "TREES", "COMMITS"])
@pytest.mark.parametrize("status", [403, 404, 409, 422])
def test_a_refusal_before_the_reference_is_githubs_and_sends_nothing_after(
    write_round, github, a_round, step, status
):
    a_round.ready(github)
    github.on(getattr(a_round, step), a_round.refused(status, "Validation Failed"))
    answer = write_round()
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.GITHUB)
    assert answer.reason == f"GitHub answered {status}: Validation Failed"
    assert answer.githubs_reason == "Validation Failed"
    assert a_round.methods(github)[-1] == ("POST", getattr(a_round, step))
    assert a_round.ref_requests(github) == []


@pytest.mark.parametrize("step", ["BLOBS", "TREES", "COMMITS"])
@pytest.mark.parametrize("status", [500, 502, 200])
def test_another_answer_before_the_reference_is_couldnt_check_and_sends_nothing_after(
    write_round, github, a_round, step, status
):
    a_round.ready(github)
    github.on(getattr(a_round, step), Reply(status, b"{}"))
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert answer.reason == f"GitHub answered {status}"
    assert a_round.methods(github)[-1] == ("POST", getattr(a_round, step))


def test_a_refusal_with_no_message_holds_no_githubs_reason(write_round, github, a_round):
    a_round.ready(github)
    github.on(a_round.TREES, Reply(422, b"{}"))
    answer = write_round()
    assert (answer.why, answer.reason) == (Why.GITHUB, "GitHub answered 422")
    assert answer.githubs_reason is None


def test_an_answer_is_never_read_as_true_or_false(write_round, github, a_round):
    a_round.ready(github)
    answer = write_round()
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


ASKED = "write round 1 on sds/x/round-1, from " + "a" * 40


@pytest.mark.parametrize(
    "given",
    [
        {"answer": "done", "commit": "a" * 40},
        {"answer": BranchWrite.DONE},
        {"answer": BranchWrite.DONE, "commit": "A" * 40},
        {"answer": BranchWrite.ALREADY_THERE, "commit": "a" * 40, "reason": "why"},
        {"answer": BranchWrite.REFUSED, "reason": "why"},
        {"answer": BranchWrite.REFUSED, "why": Why.TAKEN},
        {"answer": BranchWrite.REFUSED, "why": "taken", "reason": "why"},
        {"answer": BranchWrite.COULDNT_CHECK, "reason": " "},
        {"answer": BranchWrite.COULDNT_CHECK, "reason": "why", "why": Why.GITHUB},
        {"answer": BranchWrite.REFUSED, "why": Why.TAKEN, "reason": "why", "githubs_reason": "x"},
        {"answer": BranchWrite.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": ""},
        {"answer": BranchWrite.REFUSED, "why": Why.GITHUB, "reason": "w", "githubs_reason": "a\n"},
    ],
)
def test_an_answer_that_contradicts_itself_is_refused(given):
    with pytest.raises(ValueError):
        BranchAnswer(ASKED, **given)
