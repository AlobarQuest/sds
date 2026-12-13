"""Rule 23, the head read's call: a reply's text holds the commit asked about, the read's answer,
and the head. It never holds a branch's name or the read's reason, which may hold GitHub's words."""

import json

import pytest

from sds.modules.github.head_call import read_reply, read_reply_no_commit, reply, reply_no_commit
from tests.modules.github.head.conftest import ANSWERS, COMMIT, MARKER


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_reply_never_holds_the_reads_reason(answer):
    text = reply(COMMIT, answer)
    assert MARKER not in text
    assert set(json.loads(text)) <= {"commit", "answer", "head"}


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_read_reply_never_holds_the_reads_reason(answer):
    read = read_reply(reply(COMMIT, answer), COMMIT)
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_reply_with_no_commit_never_holds_the_reads_reason(answer):
    text = reply_no_commit(answer)
    assert MARKER not in text
    assert set(json.loads(text)) <= {"answer", "head"}


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_rule_23_a_read_reply_with_no_commit_never_holds_the_reads_reason(answer):
    read = read_reply_no_commit(reply_no_commit(answer))
    assert MARKER not in read.reason
