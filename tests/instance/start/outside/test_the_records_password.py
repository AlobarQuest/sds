"""The instance opens its record while the password of its role there is being changed: with the
secret's value, or, once that's refused, with one a rotation set aside. On a real PostgreSQL that
asks for the password; the store is a fake Bitwarden."""

import os
import secrets
import uuid
from contextlib import ExitStack
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from sds.instance.outside import outside_parts, signs_in_to_the_record
from sds.instance.outside_settings import (
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_PASSWORD_SECRET,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.modules.bitwarden.settings import ORGANIZATION, SDS_PROJECT
from sds.modules.bitwarden.temporary import temporary_key
from tests.fakes.bitwarden.conftest import FakeSdk, a_token, secret
from tests.instance.start.outside.test_readers import never_sent
from tests.record.conftest import (
    Server,
    passwords_are_asked_of,
    read_test_address,
    set_password,
    started_record,
)

IN_THE_STORE, THE_ROLES, ANOTHER = (secrets.token_hex(16) for _ in range(3))


@pytest.fixture
def at():
    """A started record whose role's password is `THE_ROLES`, and is asked for."""
    with ExitStack() as stack:
        address, database, role = started_record(stack, THE_ROLES)
        server = Server(read_test_address(os.environ))
        stack.callback(server.engine.dispose)
        passwords_are_asked_of(server, role)
        set_password(server, role, THE_ROLES)
        yield address, database, role


@pytest.fixture
def settings(at, read):
    address, database, role = at
    return read(
        **{
            RECORD_HOST.name: f'"{address.host}"',
            RECORD_PORT.name: str(address.port or 5432),
            RECORD_DATABASE.name: f'"{database}"',
            RECORD_ROLE.name: f'"{role}"',
        }
    )


@pytest.fixture
def opens(settings, tmp_path):
    """Whether the instance's outside parts, built as its start builds them, open the record, with
    `held` in the store as the secret's value and `set_aside` in a rotation's temporary secret."""
    engines = []

    def build(held, set_aside=None):
        organization, project = settings.value_of(ORGANIZATION), settings.value_of(SDS_PROJECT)
        sdk, secret_id = FakeSdk(), settings.value_of(RECORD_PASSWORD_SECRET)
        sdk.replies[secret_id] = secret(secret_id, organization, project, held)
        if set_aside is not None:
            temporary = str(uuid.uuid4())
            key = temporary_key("a made-up rotation", RECORD_PASSWORD)
            sdk.replies[temporary] = secret(temporary, organization, project, set_aside, key)
        token_file = tmp_path / "bitwarden-token"
        token_file.write_text(a_token().reveal())
        token_file.chmod(0o400)
        outside = outside_parts(
            settings,
            token_file=token_file,
            sdk=lambda api, identity: sdk,
            outbound=Outbound(never_sent, sleep=lambda seconds: None),
            stop_file=tmp_path / "wardens-stop",
            landlord_credential_file=tmp_path / "landlord-credential",
        )
        engines.append(outside.engine)
        with outside.engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar() == 1

    yield build
    for engine in engines:
        engine.dispose()


def test_the_record_opens_with_the_secrets_value(opens):
    assert opens(THE_ROLES)


def test_the_record_opens_with_the_value_set_aside_once_the_secrets_is_refused(opens, capfd):
    assert opens(IN_THE_STORE, set_aside=THE_ROLES)

    said = capfd.readouterr()
    assert IN_THE_STORE not in said.out + said.err and THE_ROLES not in said.out + said.err


@pytest.mark.parametrize("set_aside", [None, ANOTHER], ids=["none", "another value"])
def test_a_record_that_no_value_opens_isnt_opened(opens, set_aside):
    with pytest.raises(OperationalError):
        opens(IN_THE_STORE, set_aside=set_aside)


def test_a_value_written_into_the_secret_after_its_first_read_still_opens_the_record(
    opens, monkeypatch
):
    """A rotation ended its swap between the two, so nothing it set aside is the role's."""
    replies, first = FakeSdk.get, iter([IN_THE_STORE])

    def stale_at_first(sdk, *given):
        reply: Any = replies(sdk, *given)
        return replace(reply, data=replace(reply.data, value=next(first, THE_ROLES)))

    monkeypatch.setattr(FakeSdk, "get", stale_at_first)
    assert opens(THE_ROLES)


def test_whether_a_value_signs_in_has_three_answers(settings, read, at):
    asks = signs_in_to_the_record(settings)
    unreached = signs_in_to_the_record(read(**{RECORD_PORT.name: "1"}))

    assert asks(SecretValue(THE_ROLES)) is Answer.PASSED
    assert asks(SecretValue(ANOTHER)) is Answer.FAILED
    assert unreached(SecretValue(THE_ROLES)) is Answer.COULDNT_CHECK
