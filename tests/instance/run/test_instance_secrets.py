"""The instance's two secrets, read through the Bitwarden store on the placed token: alert-hub's
token at each send, and the record's password at each new connection."""

import pytest

from sds.identity_and_secrets.outbound import Outbound
from sds.instance.instance_secrets import (
    RecordPasswordUnreadError,
    TokenAtEachSend,
    client_of,
    password_into,
)
from sds.instance.outside_settings import ALERT_HUB_TOKEN_SECRET, RECORD_PASSWORD_SECRET
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send
from tests.instance.conftest import HOST
from tests.instance.run.conftest import MADE_UP_PASSWORD

ALERT = Alert(key="sds:a:b", severity="warning", status="firing", title="t", message="m")


@pytest.fixture
def sending(settings, bitwarden, hub):
    outbound = Outbound(hub, sleep=lambda seconds: None)
    return TokenAtEachSend(
        bitwarden.store(settings), client_of(settings), HOST, outbound, timeout=5
    )


def test_each_send_reads_the_token_again(sending, settings, bitwarden, hub):
    assert sending.send(ALERT).answer is Send.SENT
    assert sending.send(ALERT).answer is Send.SENT
    token_id = settings.value_of(ALERT_HUB_TOKEN_SECRET)
    assert bitwarden.reads() == [token_id, token_id]
    assert len(hub.sent) == 2


def test_a_token_that_cant_be_read_is_couldnt_send_and_sends_nothing(
    sending, settings, bitwarden, hub
):
    del bitwarden.sdk.replies[settings.value_of(ALERT_HUB_TOKEN_SECRET)]
    answer = sending.send(ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert answer.reason == "alert-hub's token couldn't be read: not there"
    assert hub.sent == []


def test_the_record_password_goes_into_the_connections_parameters(settings, bitwarden):
    parameters = {"host": "localhost"}
    password_into(bitwarden.store(settings), client_of(settings), parameters)
    assert parameters == {"host": "localhost", "password": MADE_UP_PASSWORD}
    assert bitwarden.reads() == [settings.value_of(RECORD_PASSWORD_SECRET)]


def test_a_record_password_that_cant_be_read_raises_naming_no_value(settings, bitwarden):
    bitwarden.sdk.replies.clear()
    with pytest.raises(RecordPasswordUnreadError, match="not there") as raised:
        password_into(bitwarden.store(settings), client_of(settings), {})
    assert MADE_UP_PASSWORD not in str(raised.value)
