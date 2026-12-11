"""Rule 23, the branch deleter's part: the token goes only into the Authorization header.

It never shows in a URL, a body, another header, a `repr`, or an answer's reason, even when
GitHub or the network echoes it back.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import GitHubBranchDeleter


def test_rule_23_the_token_goes_only_in_the_authorization_header(deleter, github, a_delete, made):
    a_delete.ready(github, a_delete.errors("UNPROCESSABLE"))
    a_delete.on_head(github, a_delete.THEIRS)
    deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert len(github.sent) == 3
    for sent in github.sent:
        assert made.TOKEN not in sent.url
        assert made.TOKEN.encode() not in (sent.body or b"")
        assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert not any(made.TOKEN in value for value in others)


def test_rule_23_the_token_never_shows_in_the_deleters_repr(deleter, made):
    assert made.TOKEN not in repr(deleter)
    assert made.TOKEN not in str(deleter)


def test_rule_23_a_token_given_as_text_is_refused_without_repeating_it(repository, outbound, made):
    with pytest.raises(ValueError) as refused:
        GitHubBranchDeleter(repository, made.TOKEN, outbound, timeout=made.TIMEOUT)
    assert made.TOKEN not in str(refused.value)


def echoes(token):
    errors = {"errors": [{"type": "FORBIDDEN", "message": f"bad credentials: {token}"}]}
    return {
        "an error's message": Reply(200, json.dumps(errors).encode()),
        "a 401's message": Reply(401, json.dumps({"message": token}).encode()),
        "a 5xx's message": Reply(500, json.dumps({"message": token}).encode()),
    }


@pytest.mark.parametrize("case", ["an error's message", "a 401's message", "a 5xx's message"])
def test_rule_23_a_reply_that_echoes_the_token_never_repeats_it(
    deleter, github, a_delete, made, case
):
    a_delete.ready(github, echoes(made.TOKEN)[case])
    a_delete.on_head(github, a_delete.COMMIT)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)


def test_rule_23_an_id_read_that_echoes_the_token_never_repeats_it(deleter, github, a_delete, made):
    github.on(a_delete.GRAPHQL, Reply(403, json.dumps({"message": made.TOKEN}).encode()))
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert made.TOKEN not in repr(answer)


def test_rule_23_a_sender_error_holding_the_token_never_reaches_the_answer(
    deleter_failing_update, github, a_delete, made
):
    a_delete.ready(github)
    failing = deleter_failing_update(OSError(f"refused for {made.TOKEN}"))
    answer = failing.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.ALREADY_GONE
    assert made.TOKEN not in repr(answer)
