"""Rule 25, the caller's part: its permit lets the guard send only a `GET` of the record, a `GET` of
the Warden's read, and a `POST` of an answer, to the instance's address. Anything else, the
Warden's acts among it, is refused before it's sent."""

import secrets

import pytest

from sds.change_manager.caller import Choice, permit_for
from sds.identity_and_secrets.outbound import Outbound, Refused
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web import wire
from tests.change_manager.conftest import INSTANCE, MadeUpInstance


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", wire.RECORD), ("GET", wire.WARDENS_RECORD), ("POST", wire.ANSWERS)],
)
def test_rule_25_the_permit_allows_its_three_paths(method, path):
    assert permit_for(INSTANCE)(method, INSTANCE, path) is True


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("POST", INSTANCE, wire.REQUESTS),
        ("POST", INSTANCE, "/closes"),
        ("POST", INSTANCE, "/retries"),
        ("POST", INSTANCE, "/lifts"),
        ("POST", INSTANCE, wire.WARDENS_RECORD),
        ("GET", "other.example.test", wire.WARDENS_RECORD),
        ("GET", INSTANCE, wire.ANSWERS),
        ("POST", INSTANCE, wire.RECORD),
        ("PUT", INSTANCE, wire.ANSWERS),
        ("DELETE", INSTANCE, wire.RECORD),
        ("GET", INSTANCE, wire.RECORD + "/"),
        ("GET", INSTANCE, "/"),
        ("GET", "other.example.test", wire.RECORD),
        ("POST", "instance.example.test.other.test", wire.ANSWERS),
    ],
)
def test_rule_25_the_guard_refuses_anything_else_before_sending(method, host, path):
    instance = MadeUpInstance()
    outbound = Outbound(instance, sleep=lambda seconds: None)
    with pytest.raises(Refused):
        outbound.send(
            method,
            host,
            path,
            query=(),
            headers={"User-Agent": "test"},
            permit=permit_for(INSTANCE),
            credential=SecretValue(f"made-up-token-{secrets.token_hex(16)}"),
            body=b"{}",
            timeout=5.0,
        )
    assert instance.sent == []


def test_rule_25_the_caller_sends_only_where_its_permit_allows(caller, instance, token, read_body):
    instance.replies(200, read_body)
    [work] = caller.read(token).works
    caller.answer(token, work.versions[0], Choice.APPROVE)
    caller.wardens_read(token)
    sent = [(method, url) for method, url, _headers, _body in instance.sent]
    assert sent == [
        ("GET", f"https://{INSTANCE}{wire.RECORD}"),
        ("POST", f"https://{INSTANCE}{wire.ANSWERS}"),
        ("GET", f"https://{INSTANCE}{wire.WARDENS_RECORD}"),
    ]
