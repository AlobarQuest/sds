"""Rule 30, the head read's call: a reply is GitHub's word through the module, so it's read
strictly. Any other shape, an answer of not there, and a reply about another commit are refused
with `CouldntCheck`, in fixed words that never repeat the reply."""

import json

import pytest

from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.head_call import read_reply
from tests.modules.github.head.conftest import COMMIT, HEAD, MARKER, OTHER, body

COULDNT = Read.COULDNT_CHECK.value
MALFORMED = {
    "not JSON": f"not JSON {MARKER}",
    "a list": json.dumps([COMMIT, HEAD]),
    "text": json.dumps(MARKER),
    "not text at all": b"{}",
    "None": None,
    "an unknown key": body(more=MARKER),
    "a reason": body(reason=MARKER),
    "a branch": body(branch=MARKER),
    "no commit": body(commit=None),
    "no answer": body(answer=None),
    "an unknown answer": body(answer=MARKER),
    "an answer by its name": body(answer=Read.THE_ANSWER.name),
    "an answer that isn't text": body(answer=True),
    "not there": body(answer=Read.NOT_THERE.value, head=None),
    "not there with a head": body(answer=Read.NOT_THERE.value),
    "the answer with no head": body(head=None),
    "couldn't check with a head": body(answer=COULDNT),
    "couldn't check with a reason": body(answer=COULDNT, head=None, reason=MARKER),
    "a head that isn't a commit": body(head=MARKER),
    "a head in capitals": body(head=HEAD.upper()),
    "a head that isn't text": body(head=7),
    "a head that's a list": body(head=[HEAD]),
    "a commit that isn't a commit": body(commit=COMMIT[:39]),
    "a commit that isn't text": body(commit=7),
    "another commit": body(commit=OTHER),
    "another commit, couldn't check": body(commit=OTHER, answer=COULDNT, head=None),
    "a constant": body().replace('"answer": "the answer"', '"answer": NaN'),
    "a duplicate key": body().replace('"answer"', '"commit": "' + OTHER + '", "answer"'),
    "deep nesting": '{"commit": ' + "[" * 100_000 + "]" * 100_000 + "}",
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_rule_30_a_reply_of_any_other_shape_is_couldnt_check(text):
    with pytest.raises(CouldntCheck) as refused:
        read_reply(text, COMMIT)
    assert MARKER not in str(refused.value)
    assert OTHER not in str(refused.value)
    assert HEAD.upper() not in str(refused.value)


def test_rule_30_a_well_formed_reply_is_read():
    assert read_reply(body(), COMMIT).value == HEAD
