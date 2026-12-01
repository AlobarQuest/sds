"""Rule 21, the GitHub reader's part: a read changes nothing, so running it again is safe.

Reading twice gives the same answer and sends only GETs, and the guard's bounded retry, which is
for a GET only, turns a passing gateway error into the answer.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read


def test_rule_21_reading_twice_gives_the_same_answer_and_sends_only_gets(reader, github, made):
    github.on(f"{made.REPO}/pulls/7", made.pull_request())
    first = reader.pull_request(7)
    second = reader.pull_request(7)
    assert first == second
    assert first.answer is Read.THE_ANSWER
    assert [sent.method for sent in github.sent] == ["GET", "GET"]


@pytest.mark.parametrize("status", [502, 503, 504])
def test_rule_21_a_gateway_error_on_a_read_is_tried_again(reader, github, made, waits, status):
    github.on(f"{made.REPO}/pulls/7", Reply(status, b""), made.pull_request())
    answer = reader.pull_request(7)
    assert answer.answer is Read.THE_ANSWER
    assert len(github.sent) == 2
    assert len(waits) == 1


def test_rule_21_the_retry_is_bounded(reader, github, made, waits):
    github.on(
        f"{made.REPO}/pulls/7",
        Reply(503, b""),
        Reply(503, b""),
        Reply(503, b""),
        made.pull_request(),
    )
    answer = reader.pull_request(7)
    assert answer.answer is Read.COULDNT_CHECK
    assert "503" in answer.reason
    assert len(github.sent) == 3
    assert len(waits) == 2
