"""Rule 21, the health read's part: a read can be run again without harm.

A read is one GET, which changes nothing in the app, so reading twice sends two GETs, and the
same reply gives the same answer each time.
"""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from tests.modules.health.conftest import PATH


@pytest.mark.parametrize(
    ("reply", "answer"),
    [(Reply(200, b""), Answer.PASSED), (Reply(500, b""), Answer.FAILED)],
)
def test_rule_21_reading_twice_sends_two_gets_and_each_answers_the_same(reader, app, reply, answer):
    app.answer(reply)
    first = reader.read()
    second = reader.read()
    assert first == second
    assert first.answer is answer
    assert [(sent.method, sent.path) for sent in app.sent] == [("GET", PATH), ("GET", PATH)]


def test_rule_21_a_couldnt_check_read_twice_answers_the_same(reader, app):
    app.raises = TimeoutError()
    first = reader.read()
    second = reader.read()
    assert first == second
    assert first.answer is Answer.COULDNT_CHECK
