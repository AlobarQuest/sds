"""Rule 23, the write's call: a reply's text holds the write's answer, its commit, its case, and
for a GitHub refusal GitHub's own bounded message. It never holds the answer's reason, which is
SDS's words."""

import json

import pytest

from sds.modules.github.put_call import read_reply, reply
from sds.modules.github.write_answers import Put
from tests.modules.github.put.conftest import ANSWERS, CANDIDATE, MARKER, VERIFIED

KEYS = {
    Put.DONE: {"candidate", "verified", "answer", "commit"},
    Put.ALREADY_THERE: {"candidate", "verified", "answer", "commit"},
    Put.MERGED: {"candidate", "verified", "answer", "commit", "tree", "candidate_tree"},
    Put.REFUSED: {"candidate", "verified", "answer", "why"},
    Put.COULDNT_CHECK: {"candidate", "verified", "answer"},
}


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_reply_never_holds_the_answers_reason(answer):
    text = reply(CANDIDATE, VERIFIED, answer)
    assert MARKER not in text
    githubs = {"githubs_reason"} if answer.githubs_reason is not None else set()
    assert set(json.loads(text)) == KEYS[answer.answer] | githubs


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_read_reply_never_holds_the_answers_reason(answer):
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert MARKER not in read.reason
