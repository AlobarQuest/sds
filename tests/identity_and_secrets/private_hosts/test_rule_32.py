"""Rule 32, the outbound guard's part: a setting can only narrow. The one setting that lets a
request leave over plain HTTP names one private host, at the port the code fixes for it; it can't
name a public host or another port, and every other host keeps https."""

import errno
import socket

import pytest

from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Redirected, Refused, Reply
from sds.identity_and_secrets.private_hosts import Private, PrivateHost
from tests.identity_and_secrets.private_hosts.conftest import INSTANCE, LANDLORD


@pytest.mark.parametrize(
    ("private", "url"),
    [
        (INSTANCE, "http://client-a-instance:8000/v1/ask"),
        (LANDLORD, "http://landlord-a1:8080/v1/ask"),
    ],
)
def test_rule_32_the_private_host_set_is_sent_to_over_http_at_its_own_port(
    send, network, private, url
):
    assert send(private, private.name).status == 200
    assert network.urls == [url]


@pytest.mark.parametrize("private", [INSTANCE, LANDLORD, None])
def test_rule_32_a_public_host_is_still_sent_to_over_https(send, network, private):
    send(private, "api.example.test")
    assert network.urls == ["https://api.example.test/v1/ask"]


@pytest.mark.parametrize(
    "host",
    [
        "landlord-a1",
        "client-b-instance",
        "client-a-instance2",
        "client-a-instanc",
        "Client-A-Instance",
        "client-a-instance.",
        "client-a-instance:8000",
        "client-a-instance:22",
        "client-a-instance@elsewhere",
        "localhost",
        "",
    ],
)
def test_rule_32_another_name_or_a_port_is_refused_and_nothing_is_sent(send, network, host):
    with pytest.raises(Refused):
        send(INSTANCE, host)
    assert network.urls == []


def test_rule_32_a_public_name_that_starts_like_the_private_host_keeps_https(send, network):
    send(INSTANCE, "client-a-instance.example.test")
    assert network.urls == ["https://client-a-instance.example.test/v1/ask"]


def test_rule_32_with_no_private_host_set_no_name_is_sent_to_over_http(send, network):
    with pytest.raises(Refused):
        send(None, INSTANCE.name)
    assert network.urls == []


def test_rule_32_a_private_hosts_redirect_is_never_followed(send, network):
    network.reply = Reply(307, b"")
    with pytest.raises(Redirected):
        send(INSTANCE, INSTANCE.name)
    assert len(network.urls) == 1


@pytest.mark.parametrize(
    "name",
    [
        "instance.example.test",
        "10.0.0.1",
        "2130706433",
        "0x7f000001",
        "client-a-instance:22",
        "http://client-a-instance",
        "client-a-instance/path",
        "Client-A",
        "a" * 64,
        "ends-with-",
        "",
        7,
    ],
)
def test_rule_32_a_private_host_is_only_a_containers_name(name):
    with pytest.raises(ValueError):
        PrivateHost(Private.INSTANCE, name)


def test_rule_32_the_code_names_two_private_hosts_and_no_third():
    assert {each.name: each.port for each in Private} == {"INSTANCE": 8000, "LANDLORD": 8080}


@pytest.mark.parametrize("private", ["client-a-instance", (INSTANCE, LANDLORD), [INSTANCE]])
def test_rule_32_the_guard_takes_one_private_host_and_nothing_else(send, private):
    with pytest.raises(ValueError):
        send(private, "api.example.test")


# Addresses kept for documents, and one private address that no network here holds: none is on a
# network of this machine's own, so each is reached only through a gateway.
@pytest.mark.parametrize("address", ["192.0.2.1", "198.51.100.1", "10.254.254.254"])
def test_rule_32_a_private_name_that_leads_off_its_own_networks_is_never_connected_to(
    monkeypatch, address
):
    found = [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (address, 8000))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: found)
    with pytest.raises(OSError) as refused:
        https_sender()("GET", "http://client-a-instance:8000/", {"X-Test": "t"}, None, 5.0)
    assert refused.value.errno == errno.ENETUNREACH
