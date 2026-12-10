"""Rule 21, the running-commit read's part: a read can be run again without harm.

A read is one GET, which changes nothing in the app, so reading twice sends two GETs and each
gives the same answer.
"""

from sds.modules.running_commit.answers import Report
from tests.modules.running_commit.conftest import COMMIT, PATH


def test_rule_21_reading_twice_sends_two_gets_and_each_answers_the_same(reader, app):
    first = reader.read()
    second = reader.read()
    assert first == second
    assert first.answer is Report.REPORTED
    assert first.commit == COMMIT
    assert [(sent.method, sent.path) for sent in app.sent] == [("GET", PATH), ("GET", PATH)]


def test_rule_21_a_couldnt_check_read_twice_answers_the_same(reader, app):
    app.raises = TimeoutError()
    first = reader.read()
    second = reader.read()
    assert first == second
    assert first.answer is Report.COULDNT_CHECK
