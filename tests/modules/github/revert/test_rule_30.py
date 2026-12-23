"""Rule 30, the revert writer's part: what GitHub returns is checked before it's used, and what
arrives through the rollback's call is read strictly.

A reply of any other shape is couldn't check, never done, in fixed words that never repeat the
reply. A read of the wrong shape sends nothing that writes; a commit create whose reply names
another tree or parent than was sent makes no branch.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.revert_answers import Revert
from sds.modules.github.revert_call import read_reply
from tests.modules.github.revert.conftest import BEFORE, MERGED, REVERT, TREE, WORKS_COMMIT
from tests.modules.github.revert.conftest import Revert as Made
from tests.modules.github.revert.test_revert_call import MARKER, body

SHORT = "4" * 39


def repository_reply(repository):
    return {"data": {"repository": repository}}


ID_READS = {
    "not JSON": Reply(200, MARKER.encode()),
    "a list": Reply(200, b"[]"),
    "errors": {"data": None, "errors": [{"type": "NOT_FOUND", "message": MARKER}]},
    "no data": {},
    "a null repository": repository_reply(None),
    "an id with a space": repository_reply({"id": f"R {MARKER}", "defaultBranchRef": None}),
    "no default branch key": repository_reply({"id": "R_x"}),
    "a default branch that isn't a branch": repository_reply(
        {"id": "R_x", "defaultBranchRef": {"name": "-x"}}
    ),
    "a 404": Reply(404, b"{}"),
}

HEAD_READS = {
    "not JSON": Reply(200, MARKER.encode()),
    "another ref": Made.ref(MERGED, branch="release"),
    "a short id": Made.ref(SHORT),
    "a tag": {"ref": "refs/heads/main", "object": {"type": "tag", "sha": MERGED}},
    "a 404": Reply(404, b"{}"),
}

COMMIT_READS = {
    "not JSON": Reply(200, MARKER.encode()),
    "a list": Reply(200, b"[]"),
    "another commit": Made.commit(REVERT, TREE, BEFORE),
    "a short id": Made.commit(SHORT, TREE, BEFORE),
    "no tree": {"sha": MERGED, "parents": [{"sha": BEFORE}]},
    "a short tree": Made.commit(MERGED, "e" * 39, BEFORE),
    "parents that aren't a list": {"sha": MERGED, "tree": {"sha": TREE}, "parents": {}},
    "a short parent": Made.commit(MERGED, TREE, "5" * 39),
    "a 500": Reply(500, b"{}"),
}

CREATED = {
    "another tree": Made.created(tree="d" * 40),
    "another parent": Made.created(parents=(WORKS_COMMIT,)),
    "two parents": Made.created(parents=(MERGED, BEFORE)),
    "no parent": Made.created(parents=()),
    "a short id": Made.created(sha=SHORT),
    "no commit": Made.created(sha="0" * 40),
    "the merged commit": Made.created(sha=MERGED),
    "the commit before it": Made.created(sha=BEFORE),
    "a 200": Reply(200, json.dumps(Made.commit(REVERT, TREE, MERGED)).encode()),
    "a 500": Reply(500, b"{}"),
    "not JSON": Reply(201, MARKER.encode()),
    "a list": Reply(201, b"[]"),
}


@pytest.mark.parametrize("reply", ID_READS.values(), ids=ID_READS.keys())
def test_rule_30_an_id_read_of_the_wrong_shape_writes_nothing(roll_back, github, a_revert, reply):
    a_revert.ready(github, repository=reply)
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert MARKER not in answer.reason
    assert a_revert.writes(github) == []


@pytest.mark.parametrize("reply", HEAD_READS.values(), ids=HEAD_READS.keys())
def test_rule_30_a_head_read_of_the_wrong_shape_writes_nothing(roll_back, github, a_revert, reply):
    a_revert.ready(github, default=reply)
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert MARKER not in answer.reason
    assert a_revert.writes(github) == []


# Read as the rollback's branch, each is wrong but a 404, which says there's no such branch.
BRANCH_READS = {
    "not JSON": Reply(200, MARKER.encode()),
    "another ref": Made.ref(REVERT),
    "a short id": Made.ref(SHORT, branch=Made.BRANCH),
    "a 500": Reply(500, b"{}"),
}


@pytest.mark.parametrize("reply", BRANCH_READS.values(), ids=BRANCH_READS.keys())
def test_rule_30_a_read_of_its_branch_of_the_wrong_shape_writes_nothing(
    roll_back, github, a_revert, reply
):
    a_revert.ready(github, reply)
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert MARKER not in answer.reason
    assert a_revert.writes(github) == []


@pytest.mark.parametrize("which", [MERGED, BEFORE], ids=["the merged commit", "the one before"])
@pytest.mark.parametrize("reply", COMMIT_READS.values(), ids=COMMIT_READS.keys())
def test_rule_30_a_commit_read_of_the_wrong_shape_writes_nothing(
    roll_back, github, a_revert, reply, which
):
    a_revert.ready(github)
    github.on(f"{a_revert.COMMITS}/{which}", reply)
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert MARKER not in answer.reason
    assert a_revert.writes(github) == []


@pytest.mark.parametrize("reply", COMMIT_READS.values(), ids=COMMIT_READS.keys())
def test_rule_30_a_head_commit_of_the_wrong_shape_is_never_already_there(
    roll_back, github, a_revert, reply
):
    a_revert.ready(github, a_revert.REVERT)
    github.on(f"{a_revert.COMMITS}/{a_revert.REVERT}", reply)
    answer = roll_back()
    assert answer.answer is not Revert.ALREADY_THERE
    assert answer.answer is not Revert.DONE
    assert a_revert.writes(github) == []


@pytest.mark.parametrize("reply", CREATED.values(), ids=CREATED.keys())
def test_rule_30_a_created_commit_of_the_wrong_shape_makes_no_branch(
    roll_back, github, a_revert, reply
):
    a_revert.ready(github, created=reply)
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert MARKER not in answer.reason
    assert a_revert.updates(github) == []


UPDATES = {
    "errors that aren't objects": {"errors": ["x"]},
    "an error type that isn't text": {"errors": [{"type": 7}]},
    "errors that are an empty list": {"errors": []},
}


@pytest.mark.parametrize("reply", UPDATES.values(), ids=UPDATES.keys())
def test_rule_30_an_update_reply_of_the_wrong_shape_is_settled_by_the_read(
    roll_back, github, a_revert, reply
):
    a_revert.ready(github, update=reply)
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert len(a_revert.updates(github)) == 1


REPLIES = {
    "not JSON": MARKER,
    "a list": "[]",
    "an answer of no kind": body(answer=MARKER),
    "done with no tree": body(tree=None),
    "done with a short commit": body(commit=SHORT),
    "already there with a tree": body(answer="already there"),
    "another work": body(work=f"another {MARKER}"),
    "a work that isn't text": body(work=7),
    "another merged commit": body(merged="6" * 40),
    "another branch": body(branch=f"sds/{'d' * 20}/revert-1"),
    "a branch that isn't text": body(branch=7),
    "refused with no case": body(answer="refused", commit=None, tree=None),
    "refused of no case": body(answer="refused", commit=None, tree=None, why=MARKER),
    "GitHub's reason on a moved branch": body(
        answer="refused",
        commit=None,
        tree=None,
        why="the default branch isn't at the merged commit",
        githubs_reason="x",
    ),
    "GitHub's reason of two lines": body(
        answer="refused",
        commit=None,
        tree=None,
        why="GitHub refused the rollback",
        githubs_reason="a\nb",
    ),
    "couldn't check with a commit": body(answer="couldn't check", tree=None),
    "an extra key": body(extra=MARKER),
}


@pytest.mark.parametrize("text", REPLIES.values(), ids=REPLIES.keys())
def test_rule_30_a_reply_of_any_other_shape_is_couldnt_check(text, a_revert):
    with pytest.raises(CouldntCheck) as refused:
        read_reply(text, a_revert.ROLLBACK)
    assert MARKER not in str(refused.value)
