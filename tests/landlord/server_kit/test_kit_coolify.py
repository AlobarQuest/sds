"""The kit's own Coolify asks: each reply that isn't Coolify 4.7.13's raises, and nothing is taken
from it (rule 30). What a right reply gives, the kit's runs show."""

import json

import pytest
from kit import HeldToken
from kit_coolify import KitsCoolify

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.vendors import VendorFailed


def coolify(status, reply):
    def send(method, url, headers, body, timeout, largest_body=None):
        return Reply(status, json.dumps(reply).encode())

    token = HeldToken(SecretValue("made-up-coolify-token"))
    return KitsCoolify("coolify.example.test", token, Outbound(send, sleep=lambda _: None))


CALLS = {
    "project": lambda c: c.project("made-up"),
    "destinations": lambda c: c.destinations("server1"),
    "service": lambda c: c.create_service("a", "p", "production", "s", "d", "services: {}"),
    "variables": lambda c: c.set_service_variables("service1", {"A": "b"}),
    "start": lambda c: c.start_service("service1"),
    "stop": lambda c: c.stop_service("service1"),
    "database": lambda c: c.start_database("database1"),
    "hosts": lambda c: c.set_hosts("app1", ()),
    "app": lambda c: c.start_app("app1"),
}


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("status", [401, 404, 405, 500])
def test_a_refusal_raises_without_the_token(call, status):
    with pytest.raises(VendorFailed) as failed:
        CALLS[call](coolify(status, {"message": "made-up-coolify-token"}))
    assert "made-up" not in str(failed.value)


@pytest.mark.parametrize(
    ("call", "status", "reply"),
    [
        ("project", 200, {}),
        ("project", 200, ["made-up"]),
        ("project", 200, [{"name": "made-up"}]),
        ("project", 200, [{"name": "made-up", "uuid": "../x"}]),
        ("project", 200, [{"name": "made-up", "uuid": "a1"}, {"name": "made-up", "uuid": "a2"}]),
        ("destinations", 200, [{"network": "coolify"}]),
        ("service", 201, {}),
        ("variables", 201, []),
        ("variables", 201, [{"key": "B"}]),
    ],
)
def test_a_reply_of_another_shape_raises(call, status, reply):
    with pytest.raises(VendorFailed):
        CALLS[call](coolify(status, reply))
