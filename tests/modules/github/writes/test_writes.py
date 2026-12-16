"""The GitHub writer's answers, and how a refusal's case is told."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.write_answers import Put, PutAnswer, Why

COMMIT = "a" * 40


@pytest.mark.parametrize("status", [409, 422, 403, 401, 429])
def test_a_refusal_at_the_verified_commit_is_githubs(writer, github, write, status):
    write.ready(github)
    write.on_write(github, write.refused(status, "Protected branch update failed"))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.why is Why.GITHUB
    assert answer.reason == f"GitHub answered {status}: Protected branch update failed"
    assert answer.githubs_reason == "Protected branch update failed"
    assert write.read_after_the_write(github)


def test_a_refusal_whose_branch_cant_be_read_after_is_still_githubs(writer, github, write):
    write.ready(github)
    github.on(write.READ_REF, write.ref(write.VERIFIED), Reply(404, b"{}"))
    write.on_write(github, write.refused(422))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.why is Why.GITHUB
    assert "couldn't be checked" in answer.reason
    assert answer.githubs_reason == "Update is not a fast forward"


def test_a_refusal_with_the_branch_moved_holds_no_githubs_reason(writer, github, write):
    write.ready(github, write.ELSEWHERE)
    write.on_ancestry(github, write.CANDIDATE, write.ELSEWHERE, is_ancestor=False)
    write.on_write(github, write.refused(422))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.why is Why.BRANCH_MOVED
    assert "Update is not a fast forward" in answer.reason
    assert answer.githubs_reason is None


def test_a_github_answer_with_no_message_holds_no_githubs_reason(writer, github, write):
    write.ready(github)
    write.on_write(github, Reply(422, b"{}"))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert (answer.why, answer.reason) == (Why.GITHUB, "GitHub answered 422")
    assert answer.githubs_reason is None


def test_a_refusal_with_the_branch_past_the_candidate_is_already_there(writer, github, write):
    write.ready(github, write.ELSEWHERE)
    write.on_ancestry(github, write.CANDIDATE, write.ELSEWHERE, is_ancestor=True)
    write.on_write(github, write.refused(422))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.ALREADY_THERE
    assert answer.commit == write.ELSEWHERE


def test_a_refusal_with_a_deeply_nested_body_is_still_refused(writer, github, write):
    write.ready(github)
    write.on_write(github, Reply(422, b"[" * 100_000 + b"]" * 100_000))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.reason == "GitHub answered 422"
    assert answer.githubs_reason is None


def test_a_refusal_with_the_branch_at_the_candidate_is_already_there(writer, github, write):
    write.ready(github, write.CANDIDATE)
    write.on_write(github, write.refused(422))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.ALREADY_THERE
    assert answer.commit == write.CANDIDATE


def test_a_redirect_on_the_write_is_settled_by_reading(writer, github, write):
    write.ready(github, write.CANDIDATE)
    write.on_write(github, Reply(307, b""))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.DONE
    assert len(write.writes(github)) == 1


def test_a_branch_at_the_candidate_is_already_there_with_no_comparison(writer, github, write):
    write.on_default_branch(github)
    write.on_tip(github, write.CANDIDATE)
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.ALREADY_THERE
    assert write.methods(github) == [
        ("GET", write.REPO),
        ("GET", write.BRANCH_RULE),
        ("GET", write.READ_REF),
    ]


def test_the_write_sends_json_and_names_the_writer(writer, github, write):
    write.ready(github)
    write.on_write(github, write.ref(write.CANDIDATE))
    writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    [sent] = write.writes(github)
    assert sent.headers["Content-Type"] == "application/json"
    assert sent.headers["User-Agent"] == "sds-github-writer/1"
    assert sent.headers["X-GitHub-Api-Version"] == "2022-11-28"
    reads = [sent for sent in github.sent if sent.method == "GET"]
    assert reads
    assert not any("Content-Type" in sent.headers for sent in reads)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Put.DONE},
        {"answer": Put.DONE, "commit": COMMIT, "reason": "why"},
        {"answer": Put.ALREADY_THERE, "commit": "A" * 40},
        {"answer": Put.REFUSED, "reason": "why"},
        {"answer": Put.REFUSED, "why": Why.GITHUB},
        {"answer": Put.REFUSED, "why": "GitHub refused", "reason": "why"},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "commit": COMMIT, "reason": "why"},
        {"answer": Put.COULDNT_CHECK},
        {"answer": Put.COULDNT_CHECK, "reason": "why", "why": Why.GITHUB},
        {"answer": "done", "commit": COMMIT},
        {"answer": Put.DONE, "commit": COMMIT, "githubs_reason": "Bad things"},
        {"answer": Put.COULDNT_CHECK, "reason": "why", "githubs_reason": "Bad things"},
        {"answer": Put.REFUSED, "why": Why.BRANCH_MOVED, "reason": "why", "githubs_reason": "x"},
        {"answer": Put.REFUSED, "why": Why.CANDIDATE, "reason": "why", "githubs_reason": "x"},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": ""},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": "x" * 201},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": "a\nb"},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": "ünï"},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": 7},
        {"answer": Put.REFUSED, "why": Why.GITHUB, "reason": "why", "githubs_reason": b"x"},
    ],
)
def test_an_answer_of_the_wrong_shape_is_refused(fields):
    with pytest.raises(ValueError):
        PutAnswer("a write", **fields)


@pytest.mark.parametrize("message", [None, "Protected branch update failed", "x" * 200])
def test_githubs_refusal_may_hold_githubs_reason(message):
    answer = PutAnswer("a write", Put.REFUSED, why=Why.GITHUB, reason="why", githubs_reason=message)
    assert answer.githubs_reason == message


def test_an_answer_cant_be_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(PutAnswer("a write", Put.DONE, COMMIT))
    with pytest.raises(TypeError):
        bool(Put.DONE)
