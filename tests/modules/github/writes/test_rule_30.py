"""Rule 30, the GitHub writer's part: everything GitHub returns is checked before it's used.

A reply of the wrong shape, or a value GitHub doesn't document, gives couldn't check and is never
read as a default. Before the write that means nothing is written.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.write_answers import Put

REPOSITORIES = [
    {},
    {"default_branch": None},
    {"default_branch": ""},
    {"default_branch": ["main"]},
    {"default_branch": "../other-app"},
    {"default_branch": "main\n"},
]


@pytest.mark.parametrize("body", REPOSITORIES)
def test_rule_30_a_default_branch_of_the_wrong_shape_is_couldnt_check(writer, github, write, body):
    github.on(write.REPO, body)
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert write.writes(github) == []
    assert all(path == write.REPO for _, path in write.methods(github))


def refs(write):
    good = write.ref(write.VERIFIED)
    return [
        {**good, "ref": "refs/heads/other"},
        {**good, "ref": "refs/tags/main"},
        {**good, "object": {**good["object"], "type": "tag"}},
        {**good, "object": {**good["object"], "sha": "A" * 40}},
        {**good, "object": {**good["object"], "sha": "a" * 39}},
        {**good, "object": None},
        {key: value for key, value in good.items() if key != "object"},
        [good],
    ]


@pytest.mark.parametrize("index", range(8))
def test_rule_30_a_ref_of_the_wrong_shape_is_couldnt_check(writer, github, write, index):
    write.ready(github)
    github.on(write.READ_REF, refs(write)[index])
    write.on_write(github, write.ref(write.CANDIDATE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert write.writes(github) == []


@pytest.mark.parametrize("index", range(8))
def test_rule_30_a_written_ref_of_the_wrong_shape_is_settled_by_reading(
    writer, github, write, index
):
    write.ready(github)
    write.on_write(github, refs(write)[index])
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert len(write.writes(github)) == 1


@pytest.mark.parametrize(
    "reply", [Reply(200, b"not json"), Reply(200, b"NaN"), Reply(200, b'{"ref": NaN}')]
)
def test_rule_30_a_written_reply_that_isnt_json_is_never_done(writer, github, write, reply):
    write.ready(github)
    write.on_write(github, reply)
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert len(write.writes(github)) == 1


@pytest.mark.parametrize("status", [301, 304, 404, 401, 403, 500])
def test_rule_30_a_read_before_the_write_that_fails_is_couldnt_check(writer, github, write, status):
    write.ready(github)
    github.on(write.READ_REF, Reply(status, b"{}"))
    write.on_write(github, write.ref(write.CANDIDATE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert write.writes(github) == []


def test_rule_30_ancestry_that_cant_be_read_is_couldnt_check(writer, github, write):
    write.on_default_branch(github)
    write.on_tip(github, write.VERIFIED)
    write.on_ancestry(github, write.CANDIDATE, write.VERIFIED, is_ancestor=False)
    write.on_write(github, write.ref(write.CANDIDATE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert write.writes(github) == []


@pytest.mark.parametrize(
    "message",
    ["a\nforged line", "x" * 500, 7, None, "ünïcode"],
)
def test_rule_30_githubs_reason_is_repeated_only_when_its_short_plain_text(
    writer, github, write, message
):
    write.ready(github)
    write.on_write(github, Reply(422, json.dumps({"message": message}).encode()))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert "422" in answer.reason
    assert "forged" not in answer.reason
    assert "x" * 300 not in answer.reason
    assert "ünïcode" not in answer.reason
    assert answer.githubs_reason is None


def test_rule_30_githubs_short_plain_reason_is_given(writer, github, write):
    write.ready(github)
    write.on_write(github, write.refused(422, "Protected branch update failed"))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert "Protected branch update failed" in answer.reason
    assert answer.githubs_reason == "Protected branch update failed"


@pytest.mark.parametrize(
    "body",
    [
        b'{"message": "Protected branch update failed",'
        b' "message": "Protected branch update failed"}',
        b'{"message": "Protected branch update failed", "documentation_url": NaN}',
    ],
)
def test_rule_30_a_refusal_body_that_isnt_one_json_object_gives_no_githubs_reason(
    writer, github, write, body
):
    write.ready(github)
    write.on_write(github, Reply(422, body))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.reason == "GitHub answered 422"
    assert answer.githubs_reason is None
