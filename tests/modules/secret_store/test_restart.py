"""The secret store station takes a restart's call through the restart caller the wiring joins,
names the member as acted on only when the restart started (rule 25), and refuses a restart's call
with no caller joined, or one that names nothing it may act on, before anything is asked."""

import pytest

from sds.identity_and_secrets import restart_call
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_restart import Restart, RestartAnswer
from sds.modules.secret_store.station import NAMES_NOTHING, NO_RESTARTS, SecretStoreStation
from tests.modules.secret_store.conftest import ACTOR, MEMBER, NOW, WORK_NAME, secret_store_call

APP = "member-a-app"
ASK_ID = restart_call.ask_id_of(WORK_NAME, 0)


class Restarts:
    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def restart(self, resource, ask_id):
        self.asked.append((resource, ask_id))
        return self.answer


def station_with(caller, restarts):
    return SecretStoreStation(ACTOR, caller, clock=lambda: NOW, restarts=restarts)


def test_a_started_restart_names_the_member_it_acted_on(caller):
    restarts = Restarts(RestartAnswer(Restart.STARTED, resource=APP))

    reply = station_with(caller, restarts).call(secret_store_call(restart_call.ask(APP, ASK_ID)))

    assert restarts.asked == [(APP, ASK_ID)]
    assert reply.acted_on == (MEMBER,)
    assert restart_call.read_reply(reply.data, APP, ASK_ID).answer is Restart.STARTED


def test_a_refused_restart_acted_on_nothing_and_says_the_refusal(caller):
    restarts = Restarts(RestartAnswer(Restart.REFUSED, refusal=Refusal.NOT_ON_THE_LIST))

    reply = station_with(caller, restarts).call(secret_store_call(restart_call.ask(APP, ASK_ID)))

    assert reply.acted_on == ()
    read = restart_call.read_reply(reply.data, APP, ASK_ID)
    assert read.refusal is Refusal.NOT_ON_THE_LIST


@pytest.mark.parametrize(
    ("restarts", "may_act_on", "message"),
    [(None, (MEMBER,), NO_RESTARTS), ("joined", (), NAMES_NOTHING)],
    ids=["no caller joined", "names nothing"],
)
def test_a_restart_that_cant_be_asked_is_refused_before_anything_is_asked(
    caller, restarts, may_act_on, message
):
    joined = Restarts(RestartAnswer(Restart.STARTED, resource=APP))
    station = station_with(caller, joined if restarts else None)

    with pytest.raises(ValueError, match=message):
        station.call(secret_store_call(restart_call.ask(APP, ASK_ID), may_act_on=may_act_on))

    assert joined.asked == []
