"""Rule 30, the branch writer's part: everything GitHub returns is checked before it's used.

A reply of the wrong shape at any step gives couldn't check and is never read as a default. Before
the reference request that means no branch is made: the request is never sent.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_answers import BranchWrite


def base_reads(a_round):
    good = a_round.commit(a_round.BASE, a_round.BASE_TREE)
    return [
        Reply(200, b"not json"),
        Reply(200, b"[]"),
        Reply(404, b"{}"),
        {**good, "sha": a_round.ELSEWHERE},
        {key: value for key, value in good.items() if key != "tree"},
        {**good, "tree": {"sha": "A" * 40}},
        {**good, "tree": {"sha": None}},
        {**good, "tree": a_round.BASE_TREE},
    ]


@pytest.mark.parametrize("case", range(8))
def test_rule_30_a_base_read_of_the_wrong_shape_is_couldnt_check(
    write_round, github, a_round, case
):
    a_round.ready(github)
    github.on(a_round.READ_BASE, base_reads(a_round)[case])
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert a_round.methods(github) == [("GET", a_round.READ_BASE)]


CREATED = {
    "BLOBS": [
        {"sha": "C" * 40},
        {"sha": "c" * 39},
        {"sha": None},
        {},
        {"sha": "d" * 40},
    ],
    "TREES": [{"sha": "C" * 40}, {"sha": "c" * 41}, {"sha": ["2" * 40]}, {}],
}


@pytest.mark.parametrize(
    ("step", "body"),
    [(step, body) for step, bodies in CREATED.items() for body in bodies],
)
def test_rule_30_a_blob_or_tree_of_the_wrong_shape_is_couldnt_check(
    write_round, github, a_round, step, body
):
    a_round.ready(github)
    github.on(getattr(a_round, step), a_round.created(body))
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert a_round.methods(github)[-1] == ("POST", getattr(a_round, step))


def created_commits(a_round):
    good = a_round.commit(a_round.COMMIT, a_round.TREE, a_round.BASE)
    return [
        {**good, "sha": "3" * 39},
        {key: value for key, value in good.items() if key != "sha"},
        {**good, "tree": {"sha": a_round.OTHER_TREE}},
        {**good, "tree": None},
        {**good, "parents": []},
        {**good, "parents": [{"sha": a_round.ELSEWHERE}]},
        {**good, "parents": [{"sha": a_round.BASE}, {"sha": a_round.ELSEWHERE}]},
        {**good, "parents": [a_round.BASE]},
        {**good, "parents": {"sha": a_round.BASE}},
    ]


@pytest.mark.parametrize("case", range(9))
def test_rule_30_a_created_commit_of_the_wrong_shape_is_couldnt_check_and_makes_no_branch(
    write_round, github, a_round, case
):
    a_round.ready(github)
    github.on(a_round.COMMITS, a_round.created(created_commits(a_round)[case]))
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert a_round.ref_requests(github) == []


def ref_reads(a_round):
    good = a_round.ref(a_round.THEIRS)
    return [
        Reply(200, b"not json"),
        {**good, "ref": "refs/heads/other"},
        {**good, "object": {**good["object"], "type": "tag"}},
        {**good, "object": {**good["object"], "sha": "6" * 39}},
        {key: value for key, value in good.items() if key != "object"},
    ]


@pytest.mark.parametrize("case", range(5))
def test_rule_30_a_branch_read_of_the_wrong_shape_is_couldnt_check(
    write_round, github, a_round, case
):
    a_round.ready(github, ref=Reply(500, b"{}"))
    github.on(a_round.READ_REF, ref_reads(a_round)[case])
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK


def heads(a_round):
    good = a_round.commit(a_round.THEIRS, a_round.TREE, a_round.BASE)
    return [
        Reply(404, b"{}"),
        {**good, "sha": a_round.COMMIT},
        {**good, "tree": {"sha": "2" * 39}},
        {**good, "parents": None},
        {**good, "parents": [{"sha": "A" * 40}]},
        {**good, "parents": [{}]},
    ]


@pytest.mark.parametrize("case", range(6))
def test_rule_30_a_heads_read_of_the_wrong_shape_is_couldnt_check(
    write_round, github, a_round, case
):
    a_round.ready(github, ref=Reply(500, b"{}"))
    github.on(a_round.READ_REF, a_round.ref(a_round.THEIRS))
    github.on(f"{a_round.GIT}/commits/{a_round.THEIRS}", heads(a_round)[case])
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert len(a_round.ref_requests(github)) == 1
