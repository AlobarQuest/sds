"""The logs' caller: one POST of the name and the lines asked, and the logs' text read from the
landlord's reply, handed only to the part that asked."""

import pytest

from sds.identity_and_secrets.landlord_logs import LOGS_PATH, MOST_LINES, Logs
from sds.identity_and_secrets.landlord_replies import Refusal
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.restart_logs.conftest import APP


def test_the_logs_read_are_the_text_the_landlord_gave(logs, landlord):
    landlord.answer(reply(200, {"resource": APP, "logs": "one\ntwo"}))
    answer = logs.read_logs(APP, 2)
    assert (answer.answer, answer.resource) == (Logs.READ, APP)
    assert answer.logs.reveal() == "one\ntwo"
    [sent] = landlord.sent
    assert (sent.method, sent.path, sent.json) == ("POST", LOGS_PATH, {"resource": APP, "lines": 2})


def test_fewer_lines_than_asked_and_no_lines_are_read(logs, landlord):
    landlord.answer(
        reply(200, {"resource": APP, "logs": "one"}), reply(200, {"resource": APP, "logs": ""})
    )
    assert logs.read_logs(APP, 5).logs.reveal() == "one"
    assert logs.read_logs(APP, 5).logs.reveal() == ""


def test_the_landlords_refusal_is_refused(logs, landlord):
    landlord.answer(reply(403, {"refused": "not_on_the_list"}))
    answer = logs.read_logs(APP, 2)
    assert (answer.answer, answer.refusal, answer.logs) == (
        Logs.REFUSED,
        Refusal.NOT_ON_THE_LIST,
        None,
    )


def test_a_name_of_another_shape_is_refused_and_nothing_is_sent(logs, landlord):
    assert logs.read_logs("Not A Name", 2).refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []


@pytest.mark.parametrize("lines", [0, -1, MOST_LINES + 1, "2", 2.0, True, None])
def test_lines_of_another_shape_are_the_callers_mistake(logs, landlord, lines):
    with pytest.raises(ValueError):
        logs.read_logs(APP, lines)
    assert landlord.sent == []
