"""Rule 25, the caller's part: its permit lets the guard send only a `GET` of each of the client's
reads and the Warden's, and a `POST` of an answer, of each act on a work, and of a house rule's
switch, to the instance's address. Anything else is refused before it's sent."""

import secrets

import pytest

from sds.change_manager.caller import Choice, permit_for
from sds.identity_and_secrets.outbound import Refused
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web import wire
from tests.change_manager.conftest import (
    INSTANCE,
    INSTANCE_URL,
    WORK,
    MadeUpInstance,
    read_work,
    to_the_instance,
)

READS = [*vars(wire.CLIENTS_READS).values(), *vars(wire.WARDENS_READS).values()]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        *(("GET", path) for path in READS),
        *(
            ("POST", path)
            for path in (
                wire.ANSWERS,
                wire.CANCELS,
                wire.CLOSES,
                wire.RETRIES,
                wire.LIFTS,
                wire.SWITCHES,
            )
        ),
    ],
)
def test_rule_25_the_permit_allows_its_reads_the_answer_and_the_acts(method, path):
    assert permit_for(INSTANCE)(method, INSTANCE, path) is True


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("POST", INSTANCE, wire.REQUESTS),
        ("GET", INSTANCE, wire.CANCELS),
        ("GET", INSTANCE, wire.CLOSES),
        ("PUT", INSTANCE, wire.RETRIES),
        ("DELETE", INSTANCE, wire.LIFTS),
        ("GET", INSTANCE, wire.SWITCHES),
        ("POST", "other.example.test", wire.SWITCHES),
        ("POST", INSTANCE, wire.CLOSES + "/another"),
        ("POST", "other.example.test", wire.CLOSES),
        ("POST", INSTANCE, wire.WARDENS_RECORD),
        ("GET", "other.example.test", wire.WARDENS_RECORD),
        ("GET", INSTANCE, wire.ANSWERS),
        ("POST", INSTANCE, wire.CLIENTS_READS.work),
        ("GET", INSTANCE, wire.CLIENTS_READS.work + "/another"),
        ("POST", INSTANCE, wire.RECORD),
        ("PUT", INSTANCE, wire.ANSWERS),
        ("DELETE", INSTANCE, wire.RECORD),
        ("GET", INSTANCE, wire.RECORD + "/"),
        ("GET", INSTANCE, "/"),
        ("GET", "other.example.test", wire.RECORD),
        ("POST", INSTANCE + ".other.test", wire.ANSWERS),
    ],
)
def test_rule_25_the_guard_refuses_anything_else_before_sending(method, host, path):
    instance = MadeUpInstance()
    outbound = to_the_instance(instance)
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
    work = read_work(caller, token).given
    caller.answer(token, work.versions[0], Choice.APPROVE)
    caller.read_page(wire.WARDENS_READS, token, 1)
    sent = [(method, url) for method, url, _headers, _body in instance.sent]
    assert sent == [
        ("GET", f"{INSTANCE_URL}{wire.CLIENTS_READS.work}?{wire.WORK}={WORK}"),
        ("POST", f"{INSTANCE_URL}{wire.ANSWERS}"),
        ("GET", f"{INSTANCE_URL}{wire.WARDENS_RECORD}?{wire.PAGE}=1"),
    ]
