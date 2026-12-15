"""The default branch's head: the commit the repository's default branch points at.

Two GETs, the repository itself and then its default branch's ref. Never not there.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read
from sds.modules.github.default_branch import HEAD_ASKED, HOLDS_THE_TOKEN


def on_head(github, made, branch="main", ref=None):
    github.on(made.REPO, made.repository(branch))
    github.on(f"{made.REPO}/git/ref/heads/{branch}", made.ref(made.COMMIT, branch) | (ref or {}))


def test_the_head_is_the_commit_the_default_branch_names(reader, github, made):
    on_head(github, made, branch="trunk")
    answer = reader.default_branch_head()
    assert (answer.asked, answer.answer, answer.value) == (HEAD_ASKED, Read.THE_ANSWER, made.COMMIT)


def test_the_read_sends_two_gets_with_no_body_first_the_repository_then_its_ref(
    reader, github, made
):
    on_head(github, made)
    reader.default_branch_head()
    assert [(sent.method, sent.path, sent.query, sent.body) for sent in github.sent] == [
        ("GET", made.REPO, {}, None),
        ("GET", f"{made.REPO}/git/ref/heads/main", {}, None),
    ]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"default_branch": None},
        {"default_branch": ""},
        {"default_branch": ["main"]},
        {"default_branch": "../other-app"},
        {"default_branch": "main\n"},
        {"default_branch": "a..b"},
    ],
)
def test_a_repository_without_a_default_branch_is_couldnt_check_and_reads_no_ref(
    reader, github, made, body
):
    github.on(made.REPO, body)
    answer = reader.default_branch_head()
    assert answer.answer is Read.COULDNT_CHECK
    assert [sent.path for sent in github.sent] == [made.REPO]


def test_a_default_branch_holding_the_token_is_couldnt_check_and_reads_no_ref(reader, github, made):
    github.on(made.REPO, made.repository(made.TOKEN))
    answer = reader.default_branch_head()
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == HOLDS_THE_TOKEN
    assert made.TOKEN not in repr(answer)
    assert [sent.path for sent in github.sent] == [made.REPO]


@pytest.mark.parametrize(
    "ref",
    [
        {"ref": "refs/heads/other"},
        {"ref": "refs/tags/main"},
        {"ref": None},
        {"object": {"type": "tag", "sha": "a" * 40}},
        {"object": {"type": "commit", "sha": "A" * 40}},
        {"object": {"type": "commit", "sha": "a" * 39}},
        {"object": {"type": "commit"}},
        {"object": None},
    ],
)
def test_a_ref_of_the_wrong_shape_is_couldnt_check(reader, github, made, ref):
    on_head(github, made, ref=ref)
    answer = reader.default_branch_head()
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None


@pytest.mark.parametrize("status", [401, 403, 404, 500])
def test_a_failed_ref_read_is_couldnt_check(reader, github, made, status):
    github.on(made.REPO, made.repository("main"))
    github.on(f"{made.REPO}/git/ref/heads/main", Reply(status, b"{}"))
    answer = reader.default_branch_head()
    assert answer.answer is Read.COULDNT_CHECK
    assert str(status) in answer.reason


@pytest.mark.parametrize("body", [b"not json", b"[]", b"null", b"\xff"])
def test_a_repository_reply_that_isnt_a_json_object_is_couldnt_check(reader, github, made, body):
    github.on(made.REPO, Reply(200, body))
    assert reader.default_branch_head().answer is Read.COULDNT_CHECK


def test_no_answer_is_couldnt_check(reader, github):
    github.raises = TimeoutError("timed out")
    answer = reader.default_branch_head()
    assert answer.answer is Read.COULDNT_CHECK
    assert "TimeoutError" in answer.reason


def test_an_echoed_token_in_the_ref_never_reaches_the_answer(reader, github, made):
    github.on(made.REPO, made.repository("main"))
    echoed = json.dumps({"ref": made.TOKEN, "object": {"type": "commit", "sha": made.COMMIT}})
    github.on(f"{made.REPO}/git/ref/heads/main", Reply(200, echoed.encode()))
    answer = reader.default_branch_head()
    assert answer.answer is Read.COULDNT_CHECK
    assert made.TOKEN not in answer.reason


def test_the_default_branchs_name_is_one_get_of_the_repository(reader, github, made):
    github.on(made.REPO, made.repository("trunk"))
    answer = reader.default_branch()
    assert (answer.answer, answer.value) == (Read.THE_ANSWER, "trunk")
    assert [(sent.method, sent.path) for sent in github.sent] == [("GET", made.REPO)]


def test_a_default_branchs_name_that_holds_the_token_is_couldnt_check(reader, github, made):
    github.on(made.REPO, made.repository(f"x{made.TOKEN}"))
    answer = reader.default_branch()
    assert (answer.answer, answer.reason) == (Read.COULDNT_CHECK, HOLDS_THE_TOKEN)
