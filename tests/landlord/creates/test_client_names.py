"""A client's containers reach the names they call through the proxy (gap 8): each app or Change
Manager the landlord creates gets one host entry for each name its network calls, at the proxy's
address on that client's network, which the landlord reads from Docker at the create. An address
it can't read creates nothing."""

import pytest

from sds.landlord.vendors import HostEntry
from tests.landlord.conftest import CLIENT_NAMES
from tests.landlord.creates.conftest import (
    APPS_PROXY,
    ASKS,
    B_APPS_PROXY,
    B_INSTANCE_PROXY,
    INSTANCE_PROXY,
)

A_INSTANCE_NAMES = (
    "landlord.example.test",
    "instance-a.example.test",
    "change-manager-a.example.test",
    "web-a.example.test",
)


def entries(created) -> tuple[HostEntry, ...]:
    return created.given[-1]


def test_an_instance_network_container_gets_the_landlord_and_its_own_clients_names(creating):
    path, body = ASKS["change manager"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    assert entries(created) == tuple(HostEntry(name, INSTANCE_PROXY) for name in A_INSTANCE_NAMES)


def test_an_apps_network_container_gets_its_own_clients_apps_names(creating):
    path, body = ASKS["app"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    assert entries(created) == (HostEntry("web-a.example.test", APPS_PROXY),)


@pytest.mark.parametrize(
    ("kind", "network", "address", "domain"),
    [
        ("app", "client-b-apps", B_APPS_PROXY, "web-b.example.test"),
        ("change manager", "client-b-instance", B_INSTANCE_PROXY, "change-manager-b.example.test"),
    ],
)
def test_one_clients_containers_get_no_other_clients_names(
    creating, kind, network, address, domain
):
    path, body = ASKS[kind]
    changed: dict[str, object] = {"network": network, "resource": "b-new", "domains": [domain]}
    if kind == "app":
        changed["repository"] = "b-web"
    assert creating.ask(path, body(**changed), client="client-b")[0] == 200
    [created] = creating.hosting.created
    a_names = {*CLIENT_NAMES.clients["client-a"].instance, *CLIENT_NAMES.clients["client-a"].apps}
    assert entries(created)
    assert all(each.address == address for each in entries(created))
    assert not a_names & {each.name for each in entries(created)}


def test_a_database_calls_no_name_and_gets_no_entry(creating):
    path, body = ASKS["database"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    assert all(not isinstance(each, tuple) for each in created.given)


@pytest.mark.parametrize("kind", ["app", "change manager"])
def test_a_proxy_address_it_cant_read_is_couldnt_check_and_creates_nothing(creating, kind):
    creating.launches.docker.addresses_.clear()
    path, body = ASKS[kind]
    assert creating.ask(path, body())[0] == 503
    assert creating.hosting.created == []
    assert creating.launches.journal.read_created() == {}
