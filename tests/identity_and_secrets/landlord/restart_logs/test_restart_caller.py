"""The restart's caller: one POST of the name and the ask id, and the landlord's started or
refused read from its reply."""

import pytest

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_restart import RESTART_PATH, Restart
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import CredentialAnswer, reply
from tests.identity_and_secrets.landlord.restart_logs.conftest import APP, ASK_ID

STARTED = {"resource": APP, "ask_id": ASK_ID}


def test_a_restart_started_is_the_name_asked(restarts, landlord):
    landlord.answer(reply(202, STARTED))
    answer = restarts.restart(APP, ASK_ID)
    assert (answer.answer, answer.resource) == (Restart.STARTED, APP)
    [sent] = landlord.sent
    assert (sent.method, sent.path, sent.json) == ("POST", RESTART_PATH, STARTED)


def test_the_landlords_refusal_is_refused(restarts, landlord):
    landlord.answer(reply(403, {"refused": "not_on_the_list"}))
    answer = restarts.restart(APP, ASK_ID)
    assert (answer.answer, answer.refusal) == (Restart.REFUSED, Refusal.NOT_ON_THE_LIST)


def test_a_name_of_another_shape_is_refused_and_nothing_is_sent(restarts, landlord):
    answer = restarts.restart("Not A Name", ASK_ID)
    assert (answer.answer, answer.refusal) == (Restart.REFUSED, Refusal.NOT_A_NAME)
    assert landlord.sent == []


@pytest.mark.parametrize("ask_id", ["", "Not An Id", 7, None])
def test_an_ask_id_of_another_shape_is_the_callers_mistake(restarts, landlord, ask_id):
    with pytest.raises(ValueError):
        restarts.restart(APP, ask_id)
    assert landlord.sent == []


def test_a_credential_not_placed_is_couldnt_check_and_nothing_is_sent(restarts, landlord, placed):
    placed.answer = CredentialAnswer(Read.NOT_THERE)
    assert restarts.restart(APP, ASK_ID).answer is Restart.COULDNT_CHECK
    assert landlord.sent == []


def test_asking_again_sends_the_same_ask_id(restarts, landlord):
    landlord.answer(reply(202, STARTED), reply(202, STARTED))
    first, again = restarts.restart(APP, ASK_ID), restarts.restart(APP, ASK_ID)
    assert first == again
    assert [sent.json for sent in landlord.sent] == [STARTED, STARTED]
