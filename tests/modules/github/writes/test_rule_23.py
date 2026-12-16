"""Rule 23, the GitHub writer's part: the token goes only into the Authorization header.

It never shows in a URL, a body, another header, an error, a `repr`, or an answer's reason, even
when GitHub echoes it back.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.write_answers import GITHUBS_REASON, Put, Why
from sds.modules.github.writer import GitHubWriter


def test_rule_23_the_token_goes_only_in_the_authorization_header(writer, github, write, made):
    write.ready(github)
    write.on_write(github, write.ref(write.CANDIDATE))
    writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert write.writes(github)
    for sent in github.sent:
        assert made.TOKEN not in sent.url
        assert made.TOKEN.encode() not in (sent.body or b"")
        assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert not any(made.TOKEN in value for value in others)


def test_rule_23_the_token_never_shows_in_the_writers_repr(writer, made):
    assert made.TOKEN not in repr(writer)
    assert made.TOKEN not in str(writer)


@pytest.mark.parametrize("status", [401, 403, 422, 409])
def test_rule_23_a_refusal_that_echoes_the_token_never_repeats_it(
    writer, github, write, made, status
):
    write.ready(github)
    write.on_write(github, write.refused(status, f"bad credentials: {made.TOKEN}"))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert made.TOKEN not in answer.reason
    assert made.TOKEN not in repr(answer)


@pytest.mark.parametrize("branch_read", [True, False], ids=["the case told", "the case untold"])
def test_rule_23_githubs_reason_that_echoes_the_token_is_given_as_none(
    writer, github, write, made, branch_read
):
    message = f"bad credentials: {made.TOKEN}"
    assert GITHUBS_REASON.fullmatch(message)
    write.ready(github)
    if not branch_read:
        github.on(write.READ_REF, write.ref(write.VERIFIED), Reply(404, b"{}"))
    write.on_write(github, write.refused(422, message))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert (answer.answer, answer.why) == (Put.REFUSED, Why.GITHUB)
    assert answer.githubs_reason is None
    assert made.TOKEN not in repr(answer)


def test_rule_23_an_echoed_token_never_reaches_a_couldnt_check(writer, github, write, made):
    echoed = json.dumps({"default_branch": made.TOKEN}).encode()
    github.on(write.REPO, Reply(200, echoed))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert made.TOKEN not in answer.reason
    assert write.writes(github) == []


def test_rule_23_a_sender_error_holding_the_token_never_reaches_the_answer(
    writer_failing_writes, github, write, made
):
    write.ready(github)
    writer = writer_failing_writes(OSError(f"refused for {made.TOKEN}"))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert made.TOKEN not in answer.reason
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_token_given_as_text_is_refused_without_repeating_it(repository, outbound, made):
    with pytest.raises(ValueError) as refused:
        GitHubWriter(repository, made.TOKEN, outbound, timeout=made.TIMEOUT)
    assert made.TOKEN not in str(refused.value)
    assert made.TOKEN not in repr(refused.value)


def test_rule_23_a_token_given_as_a_commit_is_refused_without_repeating_it(
    writer, github, write, made
):
    for commits in [(made.TOKEN, write.VERIFIED), (write.CANDIDATE, made.TOKEN)]:
        with pytest.raises(ValueError) as refused:
            writer.put_on_default_branch(*commits, write.HEAD)
        assert made.TOKEN not in str(refused.value)
        assert made.TOKEN not in repr(refused.value)
    assert github.sent == []
