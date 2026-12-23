"""A member's app reaches its client's apps through the proxy (gap 8): each app the landlord creates
gets one host entry for each of its client's apps' names, at the proxy's address on that client's
apps network, which the landlord reads from Docker at the create. An address it can't read creates
nothing. A Change Manager and a database call no name through the proxy, and get no entry."""

import pytest

from sds.landlord.vendors import HostEntry
from tests.landlord.creates.conftest import (
    APPS_PROXY,
    ASKS,
    B_APPS_PROXY,
)


def entries(created) -> tuple[HostEntry, ...]:
    return created.given[-1]


def test_an_apps_network_container_gets_its_own_clients_apps_names(creating):
    path, body = ASKS["app"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    assert entries(created) == (HostEntry("web-a.example.test", APPS_PROXY),)


def test_one_clients_app_gets_no_other_clients_names(creating):
    path, body = ASKS["app"]
    asked = body(
        network="client-b-apps",
        resource="b-new",
        repository="b-web",
        domains=["web-b.example.test"],
    )
    assert creating.ask(path, asked, client="client-b")[0] == 200
    [created] = creating.hosting.created
    assert entries(created) == (HostEntry("web-b.example.test", B_APPS_PROXY),)


@pytest.mark.parametrize("kind", ["database", "change manager"])
def test_what_calls_no_name_through_the_proxy_gets_no_entry_and_needs_no_address(creating, kind):
    creating.launches.docker.addresses_.clear()
    path, body = ASKS[kind]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    given = [each for part in created.given if isinstance(part, tuple) for each in part]
    assert not any(isinstance(each, HostEntry) for each in given)


def test_a_proxy_address_it_cant_read_is_couldnt_check_and_creates_nothing(creating):
    creating.launches.docker.addresses_.clear()
    path, body = ASKS["app"]
    assert creating.ask(path, body())[0] == 503
    assert creating.hosting.created == []
    assert creating.launches.journal.read_created() == {}
