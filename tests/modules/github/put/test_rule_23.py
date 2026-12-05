"""Rule 23, the write's call: a reply's text holds the write's answer, its commit, and its case,
and never the answer's reason, so none of GitHub's words reaches the record through it."""

import json

import pytest

from sds.modules.github.put_call import read_reply, reply
from sds.modules.github.write_answers import Put
from tests.modules.github.put.conftest import ANSWERS, CANDIDATE, MARKER, VERIFIED

KEYS = {
    Put.DONE: {"candidate", "verified", "answer", "commit"},
    Put.ALREADY_THERE: {"candidate", "verified", "answer", "commit"},
    Put.REFUSED: {"candidate", "verified", "answer", "why"},
    Put.COULDNT_CHECK: {"candidate", "verified", "answer"},
}


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_reply_never_holds_the_answers_reason(answer):
    text = reply(CANDIDATE, VERIFIED, answer)
    assert MARKER not in text
    assert set(json.loads(text)) == KEYS[answer.answer]


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_read_reply_never_holds_the_answers_reason(answer):
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert MARKER not in read.reason
