"""Rule 23, the branch writer's part: the token goes only into the Authorization header.

It never shows in a URL, a body, another header, an error, a `repr`, or an answer's reason, even
when GitHub echoes it back. Input that holds it is refused before anything is sent.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_answers import BranchWrite, Why
from sds.modules.github.branch_writer import GitHubBranchWriter, Removed, Written


def test_rule_23_the_token_goes_only_in_the_authorization_header(
    write_round, github, a_round, made
):
    a_round.ready(github)
    write_round()
    assert a_round.ref_requests(github)
    for sent in github.sent:
        assert made.TOKEN not in sent.url
        assert made.TOKEN.encode() not in (sent.body or b"")
        assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert not any(made.TOKEN in value for value in others)


def test_rule_23_the_token_never_shows_in_the_branch_writers_repr(branch_writer, made):
    assert made.TOKEN not in repr(branch_writer)
    assert made.TOKEN not in str(branch_writer)


@pytest.mark.parametrize("step", ["BLOBS", "TREES", "COMMITS", "REFS"])
def test_rule_23_a_refusal_that_echoes_the_token_never_repeats_it(
    write_round, github, a_round, made, step
):
    a_round.ready(github)
    github.on(getattr(a_round, step), a_round.refused(422, f"bad credentials: {made.TOKEN}"))
    answer = write_round()
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.GITHUB)
    assert made.TOKEN not in answer.reason
    assert answer.githubs_reason is None
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_branch_taken_after_an_echoed_token_never_repeats_it(
    write_round, github, a_round, made
):
    a_round.ready(github, ref=a_round.refused(422, f"bad credentials: {made.TOKEN}"))
    a_round.on_head(github, a_round.THEIRS, a_round.OTHER_TREE, a_round.BASE)
    answer = write_round()
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.TAKEN)
    assert made.TOKEN not in repr(answer)


def test_rule_23_an_echoed_token_never_reaches_a_couldnt_check(write_round, github, a_round, made):
    a_round.ready(github)
    github.on(a_round.TREES, Reply(500, json.dumps({"message": made.TOKEN}).encode()))
    answer = write_round()
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_sender_error_holding_the_token_never_reaches_the_answer(
    writer_failing_ref, write_round, github, a_round, made
):
    a_round.ready(github)
    answer = write_round(writer=writer_failing_ref(OSError(f"refused for {made.TOKEN}")))
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_token_given_as_text_is_refused_without_repeating_it(repository, outbound, made):
    with pytest.raises(ValueError) as refused:
        GitHubBranchWriter(repository, made.TOKEN, outbound, timeout=made.TIMEOUT)
    assert made.TOKEN not in str(refused.value)


def given_the_token(token):
    return [
        {"message": f"round 1 {token}"},
        {"changes": [Written(f"src/{token}.txt", b"x", "100644")]},
        {"changes": [Removed(f"src/{token}.txt")]},
        {"changes": [Written("src/a.txt", f"key = {token}\n".encode(), "100644")]},
        {"base": token},
        {"round": token},
    ]


@pytest.mark.parametrize("case", range(6))
def test_rule_23_input_holding_the_token_is_refused_without_repeating_it_and_sends_nothing(
    write_round, github, made, case
):
    with pytest.raises(ValueError) as refused:
        write_round(**given_the_token(made.TOKEN)[case])
    assert made.TOKEN not in str(refused.value)
    assert github.sent == []
