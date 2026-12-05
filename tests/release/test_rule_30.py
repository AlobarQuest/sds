"""Rule 30 at Release: the write's reply comes from outside SDS, so it's read strictly before it's
used. A reply of any other shape is couldn't check, and its error never repeats the reply."""

import json

import pytest

from sds.orchestrator.calls import Reply
from sds.release.stage import CouldntCheckError
from tests.release.conftest import BASE, COMMIT, MARKER, MEMBER, MODULE_ACTOR, AtRelease

UNREADABLE = {
    "empty": "",
    "not JSON": MARKER,
    "a list": json.dumps([COMMIT, BASE]),
    "a reason": json.dumps(
        {
            "candidate": COMMIT,
            "verified": BASE,
            "answer": "done",
            "commit": COMMIT,
            "reason": MARKER,
        }
    ),
    "an unknown answer": json.dumps({"candidate": COMMIT, "verified": BASE, "answer": MARKER}),
    "done with no commit": json.dumps({"candidate": COMMIT, "verified": BASE, "answer": "done"}),
}


@pytest.mark.parametrize("text", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_rule_30_an_unreadable_reply_is_couldnt_check(text):
    reply = Reply(by=MODULE_ACTOR, data=text, acted_on=(MEMBER,))
    raised = AtRelease().reply(reply).raised(CouldntCheckError)
    assert MARKER not in str(raised)
