"""The Coolify adapter's read of the host a database is reached at, from the address Coolify gives
for its own network: the reply is checked before it's used (rule 30), and a failure never holds
Coolify's text or the address, which has the database's password in it."""

import pytest

from sds.landlord.coolify import Coolify
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound
from tests.landlord.migrate.conftest import VALUE_MARK, address

HOST = "coolify.example.test"


def coolify(sender):
    return Coolify(HOST, Placed("made-up-coolify-token"), outbound(sender))


def test_a_databases_host_is_read_from_the_one_database():
    reply = json_reply(200, {"uuid": "dbuuida1", "internal_db_url": address("dbuuida1")})
    sender = FakeSender(reply)
    assert coolify(sender).database_host("dbuuida1") == "dbuuida1"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("GET", f"https://{HOST}/api/v1/databases/dbuuida1")


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(200, {"uuid": "dbuuida1"}),
        json_reply(200, {"internal_db_url": None}),
        json_reply(200, {"internal_db_url": f"mysql://root:{VALUE_MARK}@dbuuida1:3306/app"}),
        json_reply(200, {"internal_db_url": address("")}),
        json_reply(200, [VALUE_MARK]),
        json_reply(500, {"message": VALUE_MARK}),
    ],
)
def test_a_database_with_no_readable_address_fails_without_it(reply):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(reply)).database_host("dbuuida1")
    assert VALUE_MARK not in str(failed.value)
