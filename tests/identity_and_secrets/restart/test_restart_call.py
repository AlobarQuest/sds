"""The landlord's restart as a module call: the ask, the reply, and the reply's strict read (rule
30), and the work's one ask id (rule 21)."""

import json
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets import restart_call
from sds.identity_and_secrets.landlord_replies import Refusal, is_a_name
from sds.identity_and_secrets.landlord_restart import Restart, RestartAnswer, couldnt_restart
from sds.orchestrator.work_name import work_name

APP = "member-a-app"
ID = 'reported fact: ["client-a", "member-a", "app member-a-app down"]'
STARTED = datetime(2026, 12, 17, 2, 0, tzinfo=UTC)
WORK = work_name(ID, STARTED)
ASK_ID = restart_call.ask_id_of(WORK, 0)


def test_a_works_ask_id_is_a_landlord_name_and_the_same_every_time():
    assert is_a_name(ASK_ID)
    assert restart_call.ask_id_of(WORK, 0) == ASK_ID
    assert restart_call.ask_id_of(work_name(ID + " again", STARTED), 0) != ASK_ID
    assert restart_call.ask_id_of(WORK, 1) != ASK_ID


def test_a_work_recreated_under_the_same_id_asks_with_another_ask_id():
    recreated = work_name(ID, datetime(2026, 12, 18, 9, 30, tzinfo=UTC))
    assert restart_call.ask_id_of(recreated, 0) != ASK_ID


def test_the_ask_is_read_back_as_it_was_written():
    assert restart_call.asked(restart_call.ask(APP, ASK_ID)) == (APP, ASK_ID)


@pytest.mark.parametrize(
    "text",
    ['{"resource": "member-a-app"}', '{"resource": "Not A Name", "ask_id": "a"}', "[]", "zz"],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        restart_call.asked(text)


@pytest.mark.parametrize(
    "answer",
    [
        RestartAnswer(Restart.STARTED, resource=APP),
        RestartAnswer(Restart.REFUSED, refusal=Refusal.NOT_ON_THE_LIST),
    ],
)
def test_a_reply_is_read_back_as_its_answer(answer):
    text = restart_call.reply(APP, ASK_ID, answer)
    assert restart_call.read_reply(text, APP, ASK_ID) == answer


def test_couldnt_check_crosses_the_call_without_its_reason():
    text = restart_call.reply(APP, ASK_ID, couldnt_restart("zz-landlord-said"))

    assert "zz-landlord-said" not in text
    read = restart_call.read_reply(text, APP, ASK_ID)
    assert (read.answer, read.reason) == (Restart.COULDNT_CHECK, restart_call.COULDNT_RESTART)


def _written(**changes):
    body = {"resource": APP, "ask_id": ASK_ID, "answer": "started"} | changes
    return json.dumps({key: value for key, value in body.items() if value is not None})


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("zz-not-json", restart_call.NOT_AN_OBJECT),
        (_written(answer="restarted"), restart_call.NOT_AN_ANSWER),
        (_written(extra="zz"), restart_call.NOT_ITS_KEYS),
        (_written(answer="refused"), restart_call.NOT_ITS_KEYS),
        (_written(resource="another-app"), restart_call.NOT_ASKED),
        (_written(ask_id="work-other"), restart_call.NOT_ASKED),
        (_written(answer="refused", refused="zz"), restart_call.NOT_A_REFUSAL),
    ],
)
def test_a_reply_that_isnt_the_calls_is_couldnt_check_in_fixed_words(text, reason):
    read = restart_call.read_reply(text, APP, ASK_ID)
    assert (read.answer, read.reason) == (Restart.COULDNT_CHECK, reason)
    assert "zz" not in read.reason


def test_a_start_for_another_app_isnt_written():
    with pytest.raises(ValueError):
        restart_call.reply(APP, ASK_ID, RestartAnswer(Restart.STARTED, resource="another-app"))
