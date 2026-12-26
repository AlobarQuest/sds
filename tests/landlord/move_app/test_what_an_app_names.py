"""Which settings name what an app couldn't reach once it has moved, where the app is asked, and who
is connected to a database, on a real PostgreSQL."""

import json
from ipaddress import IPv4Address

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.landlord.named_in_settings import naming_private, naming_public, naming_server
from sds.landlord.own_address import own_address
from sds.landlord.proof_commands import connected_command
from sds.landlord.setups import HealthCheck
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, outbound
from tests.landlord.take_over.conftest import taking

__all__ = ["taking"]

PUBLIC = {"web.example.test"}
SERVER = IPv4Address("9.9.9.9")


@pytest.mark.parametrize(
    ("value", "named"),
    [
        ("https://web.example.test/x", True),
        ("WEB.example.test", True),
        ("a.example.test,web.example.test:8443", True),
        ("https://u:p@web.example.test", True),
        ("https://other-web.example.test", False),
        ("https://web.example.test.example.org", False),
        ("hello@web.example.test", False),
        ("Shop <hello@web.example.test>", False),
        ("made up", False),
    ],
)
def test_a_setting_that_names_a_public_name(value, named):
    assert naming_public({"A": value}, PUBLIC) == (["A"] if named else [])


@pytest.mark.parametrize(
    ("value", "named"),
    [
        ("redis://cache:6379/0", True),
        ("redis://:p@cache/0", True),
        ("cache", True),
        ("CACHE:6379", True),
        ("http://192.168.1.4:80", True),
        ("10.0.1.5", True),
        ("http://host.docker.internal:80", True),
        ("https://cache.example.test", False),
        ("http://127.0.0.1:80", False),
        ("0.0.0.0", False),
        ("https://192.0.2.1", True),
        ("https://9.9.9.9", False),
        ("cache-control: no", False),
        ("cache://made-up", False),
        ("root:pw@tcp(cache:3306)/app", True),
        ('{"host":"cache","port":6379}', True),
        ('"cache"', True),
        ("a.cache", False),
        ('{"host":"10.0.1.5"}', True),
        ("http://[fd00::1]:9200/x", True),
        ("fd00::1", True),
        ("FD00:0:0:0:0:0:0:1", True),
        ("http://[fe80::1%25eth0]:80", True),
        ("redis://u:p@[fd00::1]:6379/0", True),
        ('{"host":"fd00::1","port":6379}', True),
        ("fd00::1:6379", True),
        ("[::ffff:10.0.1.5]:80", True),
        ("[::ffff:a00:105]:80", True),
        ("http://[::1]:80", False),
        ("[::]:80", False),
        ("::ffff:127.0.0.1", False),
        ("::ffff:7f00:1", False),
        ("https://[2620:fe::fe]/x", False),
        ("12:30:45", False),
        ("fd:00:11:22:33:44", False),
        ("std::fd00", False),
    ],
)
def test_a_setting_that_names_a_private_host(value, named):
    assert naming_private({"A": value}, {"cache"}) == (["A"] if named else [])


@pytest.mark.parametrize(
    ("value", "named"),
    [
        ("9.9.9.9", True),
        ("http://9.9.9.9:7700/x", True),
        ("postgres://u:p@9.9.9.9:5432/shop", True),
        ("deploy@9.9.9.9", True),
        ("a.example.test,9.9.9.9:8443", True),
        ("[::ffff:9.9.9.9]:80", True),
        ("[::ffff:909:909]:80", True),
        ("http://9.9.9.10:7700", False),
        ("19.9.9.9", False),
        ("9.9.9.99", False),
        ("1.9.9.9.9", False),
        ("https://web.example.test", False),
    ],
)
def test_a_setting_that_names_the_servers_own_address(value, named):
    assert naming_server({"A": value}, SERVER) == (["A"] if named else [])


def _asked(address, *replies):
    sender = FakeSender(*replies)
    address.ask(outbound(sender))
    return [each.url for each in sender.sent]


def test_an_app_is_asked_at_each_address_for_its_health_checks_path():
    address = own_address(("https://b.example.test", "https://a.example.test"), CHECK)
    redirects = Reply(301, b"", "https://b.example.test/up")
    assert _asked(address, redirects, Reply(204, b"")) == [
        "https://a.example.test/up",
        "https://b.example.test/up",
    ]


CHECK = HealthCheck("/up", 204)


@pytest.mark.parametrize(
    "reply",
    [
        Reply(200, b""),
        Reply(500, b""),
        Reply(302, b"", "/x"),
        Reply(302, b""),
        Reply(302, b"", "https://elsewhere.example.test/"),
        Reply(302, b"", "http://a.example.test/up"),
    ],
)
def test_an_app_that_doesnt_answer_as_its_health_check_does_fails(reply):
    with pytest.raises(VendorFailed):
        _asked(own_address(("https://a.example.test",), CHECK), reply)


@pytest.mark.parametrize(("status", "fits"), [(200, True), (404, False), (503, False)])
def test_with_a_command_for_its_health_check_any_good_status_will_do(status, fits):
    address = own_address(("https://a.example.test",), HealthCheck(None, 200))
    # A GET that meets a gateway error is asked again, so there's a reply for each.
    replies = [Reply(status, b"")] * 3
    if fits:
        assert _asked(address, *replies) == ["https://a.example.test/"]
        return
    with pytest.raises(VendorFailed):
        _asked(address, *replies)


@pytest.mark.parametrize("domains", [(), ("http://a.example.test",), ("https://a.example.test/x",)])
def test_an_app_with_no_whole_https_address_cant_be_asked(domains):
    with pytest.raises(VendorFailed):
        own_address(domains, CHECK)


def test_who_is_connected_is_read_from_the_whole_server(taking):
    code, output, errors = taking.docker._local(connected_command(30), b"")
    assert (code, errors) == (0, b"")
    asks = (*connected_command(30)[:-1], "SELECT host(inet_client_addr())")
    _, own, _ = taking.docker._local(asks, b"")
    assert own.strip().decode() in json.loads(output)


def test_addresses_that_only_redirect_to_each_other_fail():
    address = own_address(("https://a.example.test", "https://b.example.test"), CHECK)
    to_b, to_a = (Reply(302, b"", f"https://{each}.example.test/up") for each in ("b", "a"))
    with pytest.raises(VendorFailed):
        _asked(address, to_b, to_a)


def test_with_a_command_for_its_health_check_a_redirect_to_its_own_page_will_do():
    address = own_address(("https://a.example.test",), HealthCheck(None, 200))
    assert _asked(address, Reply(302, b"", "/sign-in")) == ["https://a.example.test/"]


def test_a_user_that_may_not_see_every_other_isnt_taken_as_nobody_connected(taking):
    role = f"{taking.server.prefix}_sees_little"
    taking.server.run(f"CREATE ROLE {role} NOLOGIN")
    try:
        given = f"SET ROLE {role}; " + connected_command(30)[-1]
        code, output, _ = taking.docker._local((*connected_command(30)[:-1], given), b"")
        assert (code, output.strip()) == (0, b"")
    finally:
        taking.server.run(f"DROP ROLE IF EXISTS {role}")


@pytest.mark.parametrize(
    ("to", "fits"),
    [("/up", True), (":443/up", True), ("/broken", False), ("/up?x=1", False), (":8443/up", False)],
)
def test_a_redirect_to_another_address_has_to_lead_to_the_page_asked_there(to, fits):
    address = own_address(("https://a.example.test", "https://b.example.test"), CHECK)
    replies = (Reply(302, b"", f"https://b.example.test{to}"), Reply(204, b""))
    if fits:
        assert len(_asked(address, *replies)) == 2
    else:
        with pytest.raises(VendorFailed):
            _asked(address, *replies)
