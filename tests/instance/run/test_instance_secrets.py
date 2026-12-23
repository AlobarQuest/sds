"""The instance's three secrets, read through the Bitwarden store on the placed token: alert-hub's
token at each send, the record's password at each new connection, and Change Manager's credential
once, at the start, kept only as its fingerprint. The writer and the temporaries a rotation uses,
on the same token: the writer writes Change Manager's credential alone, and the temporaries make
its temporary and the old value's copy, never a main secret."""

import pytest

from sds.identity_and_secrets.inventory import (
    ALERT_HUB_TOKEN,
    CHANGE_MANAGER_CREDENTIAL_KEPT,
    RECORD_PASSWORD,
)
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.rotation_listing import CredentialUnreadError
from sds.identity_and_secrets.store import (
    Create,
    Delete,
    Read,
    TemporaryRead,
    Write,
    create_temporary,
    delete_temporary,
    read,
    read_temporary,
    write,
)
from sds.identity_and_secrets.values import SecretValue
from sds.instance.instance_secrets import (
    CHANGE_MANAGER_CREDENTIAL,
    RecordPasswordUnreadError,
    TokenAtEachSend,
    change_managers_credential,
    client_of,
    password_into,
    temporaries_for,
    writer_for,
)
from sds.instance.outside_settings import (
    ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    RECORD_PASSWORD_SECRET,
)
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send
from tests.instance.conftest import HOST
from tests.instance.run.conftest import MADE_UP_CREDENTIAL, MADE_UP_PASSWORD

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


def listed(settings, bitwarden, record):
    temporaries = temporaries_for(settings, bitwarden.token, sdk=bitwarden.factory)
    return change_managers_credential(record, bitwarden.store(settings), temporaries)


def test_change_managers_credential_is_listed_by_its_fingerprint_alone(settings, bitwarden, record):
    credential = listed(settings, bitwarden, record)
    assert credential.opens(SecretValue(MADE_UP_CREDENTIAL))
    assert not credential.opens(SecretValue("another-made-up-credential"))
    assert bitwarden.reads() == [settings.value_of(CHANGE_MANAGER_CREDENTIAL_SECRET)]
    assert MADE_UP_CREDENTIAL not in repr(vars(credential))


def test_change_managers_credential_that_isnt_there_raises_naming_it(settings, bitwarden, record):
    del bitwarden.sdk.replies[settings.value_of(CHANGE_MANAGER_CREDENTIAL_SECRET)]
    with pytest.raises(CredentialUnreadError) as raised:
        listed(settings, bitwarden, record)
    assert raised.value.secret == CHANGE_MANAGER_CREDENTIAL
    assert raised.value.why == "not there"


NEW = SecretValue("made-up-new-change-manager-credential")
WORK = "made-up-rotation"


def test_the_writer_writes_change_managers_credential_alone(settings, bitwarden):
    client = client_of(settings)
    writer = writer_for(settings, bitwarden.token, sdk=bitwarden.factory)

    assert write(writer, client, CHANGE_MANAGER_CREDENTIAL, NEW).answer is Write.WRITTEN
    assert read(bitwarden.store(settings), client, CHANGE_MANAGER_CREDENTIAL).value == NEW
    for other in (RECORD_PASSWORD, ALERT_HUB_TOKEN, CHANGE_MANAGER_CREDENTIAL_KEPT):
        assert write(writer, client, other, NEW).answer is Write.REFUSED


@pytest.mark.parametrize("name", [CHANGE_MANAGER_CREDENTIAL, CHANGE_MANAGER_CREDENTIAL_KEPT])
def test_the_temporaries_make_read_and_delete_a_rotations_two(settings, bitwarden, name):
    client = client_of(settings)
    temporaries = temporaries_for(settings, bitwarden.token, sdk=bitwarden.factory)

    made = create_temporary(temporaries, client, WORK, name, NEW)
    assert made.answer is Create.CREATED
    assert made.secret_id is not None
    held = read_temporary(temporaries, client, WORK, name, made.secret_id)
    assert (held.answer, held.value) == (TemporaryRead.THE_VALUE, NEW)
    gone = delete_temporary(temporaries, client, WORK, name, made.secret_id)
    assert gone.answer is Delete.DELETED


def test_the_temporaries_never_take_a_main_secret(settings, bitwarden):
    client = client_of(settings)
    temporaries = temporaries_for(settings, bitwarden.token, sdk=bitwarden.factory)

    for setting in (RECORD_PASSWORD_SECRET, CHANGE_MANAGER_CREDENTIAL_SECRET):
        main = settings.value_of(setting)
        gone = delete_temporary(temporaries, client, WORK, CHANGE_MANAGER_CREDENTIAL, main)
        assert gone.answer is Delete.REFUSED
    assert create_temporary(temporaries, client, WORK, RECORD_PASSWORD, NEW).answer is (
        Create.REFUSED
    )
    assert read(bitwarden.store(settings), client, RECORD_PASSWORD).answer is Read.THE_VALUE
