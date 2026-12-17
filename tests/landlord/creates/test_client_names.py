"""A client's containers reach the names they call through the proxy (gap 8): each app or Change
Manager the landlord creates gets one host entry for each of the landlord's client names, at the
proxy's address on that client's network, which the landlord reads from Docker at the create. An
address it can't read creates nothing."""

from ipaddress import IPv4Address

import pytest

from sds.landlord.client_names import PROXY, HostEntry
from tests.landlord.conftest import CLIENT_NAMES
from tests.landlord.creates.conftest import ASKS

APPS_PROXY = IPv4Address("10.240.250.2")
INSTANCE_PROXY = IPv4Address("10.240.251.2")


@pytest.fixture
def proxied(creating):
    docker = creating.launches.docker
    docker.addresses_[("client-a-apps", PROXY)] = APPS_PROXY
    docker.addresses_[("client-a-instance", PROXY)] = INSTANCE_PROXY
    return creating


@pytest.mark.parametrize(("kind", "address"), [("app", APPS_PROXY), ("change manager", INSTANCE_PROXY)])
def test_a_created_container_gets_each_name_at_the_proxys_address_on_its_network(
    proxied, kind, address
):
    path, body = ASKS[kind]
    assert proxied.ask(path, body())[0] == 200
    [created] = proxied.hosting.created
    assert created.given[-1] == tuple(HostEntry(name, address) for name in CLIENT_NAMES)


def test_a_database_calls_no_name_and_gets_no_entry(proxied):
    path, body = ASKS["database"]
    assert proxied.ask(path, body())[0] == 200
    [created] = proxied.hosting.created
    assert all(not isinstance(each, tuple) for each in created.given)


@pytest.mark.parametrize("kind", ["app", "change manager"])
def test_a_proxy_address_it_cant_read_is_couldnt_check_and_creates_nothing(creating, kind):
    path, body = ASKS[kind]
    assert creating.ask(path, body())[0] == 503
    assert creating.hosting.created == []
    assert creating.launches.journal.read_created() == {}
