"""Rule 30, the branch deleter's part: what GitHub returns is checked before it's used, and what
arrives through the delete's call is read strictly.

A reply of any other shape is couldn't check, in fixed words that never repeat the reply. An id
read of the wrong shape sends no `updateRefs`.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_delete_call import read_reply
from tests.modules.github.branch_delete.test_branch_delete_call import BRANCH, COMMIT, MARKER, body


def repository_reply(repository):
    return {"data": {"repository": repository}}


ID_READS = {
    "not JSON": Reply(200, MARKER.encode()),
    "a list": Reply(200, b"[]"),
    "errors": {"data": None, "errors": [{"type": "NOT_FOUND", "message": MARKER}]},
    "errors beside data": repository_reply({"id": "R_x", "defaultBranchRef": None})
    | {"errors": []},
    "no data": {},
    "no repository": {"data": {}},
    "a null repository": repository_reply(None),
    "no id": repository_reply({"defaultBranchRef": None}),
    "an id that isn't text": repository_reply({"id": 7, "defaultBranchRef": None}),
    "an empty id": repository_reply({"id": "", "defaultBranchRef": None}),
    "an id with a space": repository_reply({"id": f"R {MARKER}", "defaultBranchRef": None}),
    "no default branch key": repository_reply({"id": "R_x"}),
    "a default branch of no name": repository_reply({"id": "R_x", "defaultBranchRef": {}}),
    "a default branch that isn't a branch": repository_reply(
        {"id": "R_x", "defaultBranchRef": {"name": "-x"}}
    ),
    "a default branch that's a list": repository_reply({"id": "R_x", "defaultBranchRef": []}),
    "a 404": Reply(404, b"{}"),
}


@pytest.mark.parametrize("reply", ID_READS.values(), ids=ID_READS.keys())
def test_rule_30_an_id_read_of_another_shape_is_couldnt_check_and_deletes_nothing(
    deleter, github, a_delete, reply
):
    github.on(a_delete.GRAPHQL, reply)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert MARKER not in repr(answer)
    assert a_delete.updates(github) == []


UPDATES = {
    "data that isn't an object": {"data": []},
    "an update that isn't an object": {"data": {"updateRefs": "done"}},
    "errors that aren't a list": {"errors": {"type": "NOT_FOUND"}},
    "an empty list of errors": {"errors": []},
    "an error that isn't an object": {"errors": ["NOT_FOUND"]},
    "a type that isn't text": {"errors": [{"type": ["NOT_FOUND"]}]},
}


@pytest.mark.parametrize("update", UPDATES.values(), ids=UPDATES.keys())
def test_rule_30_an_update_reply_of_another_shape_is_an_unknown_outcome(
    deleter, github, a_delete, update
):
    a_delete.ready(github, update)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.ALREADY_GONE
    assert len(a_delete.updates(github)) == 1


@pytest.mark.parametrize(
    "ref",
    [
        {"ref": "refs/heads/main", "object": {"type": "commit", "sha": "6" * 40}},
        {"ref": f"refs/heads/{BRANCH}", "object": {"type": "tag", "sha": "6" * 40}},
        {"ref": f"refs/heads/{BRANCH}", "object": {"type": "commit", "sha": MARKER}},
        {"ref": f"refs/heads/{BRANCH}"},
        [],
    ],
    ids=["another ref", "a tag", "a sha that isn't a commit", "no object", "a list"],
)
def test_rule_30_a_branch_read_of_another_shape_is_couldnt_check(deleter, github, a_delete, ref):
    a_delete.ready(github, a_delete.errors("UNPROCESSABLE"))
    github.on(a_delete.READ_REF, ref)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert MARKER not in repr(answer)


MALFORMED = {
    "not JSON": f"not JSON {MARKER}",
    "a list": json.dumps([BRANCH, COMMIT]),
    "not text at all": b"{}",
    "None": None,
    "an unknown key": body(more=MARKER),
    "a reason": body(reason=MARKER),
    "no branch": body(branch=None),
    "no commit": body(commit=None),
    "no answer": body(answer=None),
    "an unknown answer": body(answer=MARKER),
    "an answer by its name": body(answer=BranchDelete.DELETED.name),
    "an answer that isn't text": body(answer=True),
    "left with no head": body(answer=BranchDelete.LEFT.value),
    "deleted with a head": body(head="6" * 40),
    "already gone with a head": body(answer=BranchDelete.ALREADY_GONE.value, head="6" * 40),
    "couldn't check with a head": body(answer=BranchDelete.COULDNT_CHECK.value, head="6" * 40),
    "a head that isn't a commit": body(answer=BranchDelete.LEFT.value, head=MARKER),
    "a head in capitals": body(answer=BranchDelete.LEFT.value, head="A" * 40),
    "a commit that isn't a commit": body(commit=COMMIT[:39]),
    "a commit that isn't text": body(commit=7),
    "another commit": body(commit="6" * 40),
    "a branch that isn't text": body(branch=7),
    "another branch": body(branch="sds/" + "b" * 20 + "/round-1"),
    "a constant": body().replace('"answer": "deleted"', '"answer": NaN'),
    "a duplicate key": body().replace('"answer"', '"commit": "' + "6" * 40 + '", "answer"'),
    "deep nesting": '{"commit": ' + "[" * 100_000 + "]" * 100_000 + "}",
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_rule_30_a_call_reply_of_any_other_shape_is_couldnt_check(text):
    with pytest.raises(CouldntCheck) as refused:
        read_reply(text, BRANCH, COMMIT)
    assert MARKER not in str(refused.value)
