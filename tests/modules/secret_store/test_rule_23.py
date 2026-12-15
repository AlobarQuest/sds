"""Rule 23, the secret store station's part: a set's value goes to the landlord and never into the
reply, and the landlord credential never reaches a reply."""

from sds.identity_and_secrets import set_call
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
