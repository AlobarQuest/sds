"""Rule 30, the write's call: a reply is GitHub's word through the module, so it's read strictly.
Any other shape, and a reply about another candidate or another verified commit, are refused with
`CouldntCheck`, in fixed words that never repeat the reply."""

import json

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.github.put_call import read_reply
from sds.modules.github.write_answers import Put, Why
from tests.modules.github.put.conftest import (
    CANDIDATE,
    MARKER,
    OTHER,
    VERIFIED,
    body,
    refused_by_github,
)

REFUSED = Put.REFUSED.value
MALFORMED = {
    "not JSON": f"not JSON {MARKER}",
    "a list": json.dumps([CANDIDATE, VERIFIED]),
    "text": json.dumps(MARKER),
    "not text at all": b"{}",
    "an unknown key": body(more=MARKER),
    "a reason": body(reason=MARKER),
    "no candidate": body(candidate=None),
    "no verified": body(verified=None),
    "no answer": body(answer=None),
    "an unknown answer": body(answer=MARKER),
    "an answer that isn't text": body(answer=True),
    "done with no commit": body(commit=None),
    "already there with no commit": body(answer=Put.ALREADY_THERE.value, commit=None),
    "done with a case": body(why=Why.GITHUB.value),
    "refused with no case": body(answer=REFUSED, commit=None),
    "refused with a commit": body(answer=REFUSED, why=Why.GITHUB.value),
    "refused with an unknown case": body(answer=REFUSED, commit=None, why=MARKER),
    "refused with a case by its name": body(answer=REFUSED, commit=None, why=Why.GITHUB.name),
    "couldn't check with a commit": body(answer=Put.COULDNT_CHECK.value),
    "a commit that isn't a commit": body(commit=MARKER),
    "a commit in capitals": body(commit=CANDIDATE.upper()),
    "a commit that isn't text": body(commit=7),
    "a candidate that isn't a commit": body(candidate=CANDIDATE[:39]),
    "another candidate": body(candidate=OTHER),
    "another verified": body(verified=OTHER),
    "the two swapped": body(candidate=VERIFIED, verified=CANDIDATE),
    "a constant": body().replace('"answer": "done"', '"answer": NaN'),
    "a duplicate key": body().replace('"answer"', '"candidate": "' + OTHER + '", "answer"'),
    "GitHub's reason on done": body(githubs_reason=MARKER),
    "GitHub's reason on already there": body(answer=Put.ALREADY_THERE.value, githubs_reason=MARKER),
    "GitHub's reason on couldn't check": body(
        answer=Put.COULDNT_CHECK.value, commit=None, githubs_reason=MARKER
    ),
    "GitHub's reason on BRANCH_MOVED": refused_by_github(
        why=Why.BRANCH_MOVED.value, githubs_reason=MARKER
    ),
    "GitHub's reason on CANDIDATE": refused_by_github(
        why=Why.CANDIDATE.value, githubs_reason=MARKER
    ),
    "GitHub's reason too long": refused_by_github(githubs_reason=MARKER * 20),
    "GitHub's reason empty": refused_by_github(githubs_reason=""),
    "GitHub's reason on two lines": refused_by_github(githubs_reason=f"{MARKER}\n{MARKER}"),
    "GitHub's reason not printable ASCII": refused_by_github(githubs_reason=f"{MARKER} ü"),
    "GitHub's reason a number": refused_by_github(githubs_reason=7),
    "GitHub's reason a list": refused_by_github(githubs_reason=[MARKER]),
    "GitHub's reason null": refused_by_github().replace(
        '"githubs_reason": "Protected branch update failed"', '"githubs_reason": null'
    ),
    "deep nesting": '{"candidate": ' + "[" * 100_000 + "]" * 100_000 + "}",
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_rule_30_a_reply_of_any_other_shape_is_couldnt_check(text):
    with pytest.raises(CouldntCheck) as refused:
        read_reply(text, CANDIDATE, VERIFIED)
    assert MARKER not in str(refused.value)
    assert OTHER not in str(refused.value)


def test_rule_30_the_reply_read_is_the_one_for_the_candidate_asked():
    with pytest.raises(ValueError):
        read_reply(body(), "main", VERIFIED)
