"""Rule 23, the revert writer's part: the token goes only into the Authorization header.

It never shows in a URL, a body, another header, a `repr`, an answer's question, its reason, or
GitHub's reason, even when GitHub or the network echoes it back.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.revert_answers import Revert
from sds.modules.github.revert_writer import GitHubRevertWriter


def test_rule_23_the_token_goes_only_in_the_authorization_header(roll_back, github, a_revert, made):
    a_revert.ready(github, a_revert.MERGED, a_revert.MERGED, update=a_revert.errors("FORBIDDEN"))
    roll_back()
    assert len(github.sent) == 7
    for sent in github.sent:
        assert made.TOKEN not in sent.url
        assert made.TOKEN.encode() not in (sent.body or b"")
        assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert not any(made.TOKEN in value for value in others)


def test_rule_23_the_token_never_shows_in_the_writers_repr(writer, made):
    assert made.TOKEN not in repr(writer)
    assert made.TOKEN not in str(writer)


def test_rule_23_a_token_given_as_text_is_refused_without_repeating_it(repository, outbound, made):
    with pytest.raises(ValueError) as refused:
        GitHubRevertWriter(repository, made.TOKEN, outbound, timeout=made.TIMEOUT)
    assert made.TOKEN not in str(refused.value)


def test_rule_23_a_work_that_holds_the_token_is_refused_before_anything_is_sent(
    writer, github, a_revert, made
):
    with pytest.raises(ValueError) as refused:
        writer.roll_back(f"a work {made.TOKEN}", a_revert.MERGED, a_revert.BEFORE)
    assert made.TOKEN not in str(refused.value)
    assert github.sent == []


def echoes(token):
    errors = {"errors": [{"type": "FORBIDDEN", "message": f"bad credentials: {token}"}]}
    return {
        "an error's message": Reply(200, json.dumps(errors).encode()),
        "a 401's message": Reply(401, json.dumps({"message": token}).encode()),
        "a 5xx's message": Reply(500, json.dumps({"message": token}).encode()),
    }


@pytest.mark.parametrize("case", ["an error's message", "a 401's message", "a 5xx's message"])
def test_rule_23_a_move_reply_that_echoes_the_token_never_repeats_it(
    roll_back, github, a_revert, made, case
):
    a_revert.ready(github, a_revert.MERGED, a_revert.MERGED, update=echoes(made.TOKEN)[case])
    answer = roll_back()
    assert answer.answer in {Revert.REFUSED, Revert.COULDNT_CHECK}
    assert answer.githubs_reason is None
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_create_refusal_that_echoes_the_token_never_repeats_it(
    roll_back, github, a_revert, made
):
    a_revert.ready(github, created=Reply(403, json.dumps({"message": made.TOKEN}).encode()))
    answer = roll_back()
    assert answer.answer is Revert.REFUSED
    assert answer.githubs_reason is None
    assert made.TOKEN not in repr(answer)


def test_rule_23_an_id_read_that_echoes_the_token_never_repeats_it(
    roll_back, github, a_revert, made
):
    github.on(a_revert.GRAPHQL, Reply(403, json.dumps({"message": made.TOKEN}).encode()))
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_default_branch_that_holds_the_token_is_never_read_or_repeated(
    roll_back, github, a_revert, made
):
    a_revert.ready(github, repository=a_revert.repository(default_branch=f"x-{made.TOKEN}"))
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)
    assert a_revert.methods(github) == [("POST", "/graphql")]


def test_rule_23_a_sender_error_holding_the_token_never_reaches_the_answer(
    writer_failing_update, github, a_revert, made
):
    a_revert.ready(github)
    failing = writer_failing_update(OSError(f"refused for {made.TOKEN}"))
    answer = failing.roll_back(a_revert.WORK, a_revert.MERGED, a_revert.BEFORE)
    assert answer.answer is Revert.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)
