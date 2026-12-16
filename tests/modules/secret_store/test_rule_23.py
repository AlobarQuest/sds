"""Rule 23, the secret store station's part: a set's value goes to the landlord and never into the
reply, and the landlord credential never reaches a reply. A placed value goes only into the
landlord's body: never into an answer, a reason, an exception's text, or a log line."""

import logging

import pytest
import structlog

from sds.identity_and_secrets import set_call
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, RESOURCE_NAME
from tests.modules.secret_store.conftest import secret_store_call

VALUE = "zz-made-up-setting-value-r23"


def test_rule_23_a_sets_value_never_reaches_the_reply(station, landlord):
    reply = station.call(secret_store_call(set_call.ask(RESOURCE_NAME, "FEATURE_FLAG", VALUE)))
    [sent] = landlord.sent
    assert VALUE.encode() in (sent.body or b"")
    assert VALUE not in reply.data
    assert CREDENTIAL not in reply.data
    assert CREDENTIAL not in repr(reply)


def test_rule_23_a_placed_value_reaches_only_the_landlords_body(station, landlord, caplog):
    caplog.set_level(logging.DEBUG)
    with structlog.testing.capture_logs() as logged:
        answer = station.place_secret(
            RESOURCE_NAME, "change-manager-credential", SecretValue(VALUE)
        )
        landlord.raises = ConnectionError(f"reset while sending {VALUE}")
        failed = station.place_secret(
            RESOURCE_NAME, "change-manager-credential", SecretValue(VALUE)
        )
        with pytest.raises(ValueError) as raised:
            station.place_secret(RESOURCE_NAME, "Not A Name", SecretValue(VALUE))
    assert VALUE.encode() in (landlord.sent[0].body or b"")
    for text in (repr(answer), repr(failed), failed.reason, str(raised.value), caplog.text):
        assert VALUE not in text
    assert VALUE not in repr(logged)
