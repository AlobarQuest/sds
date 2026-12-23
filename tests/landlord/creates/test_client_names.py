"""A member's app reaches its client's apps through the proxy (gap 8): each app the landlord creates
gets one host entry for each of its client's apps' names, at the proxy's address on that client's
apps network, which the landlord works out from the subnet Docker gives at the create. A subnet it
can't read creates nothing. A Change Manager gets the public names served on this server that SDS's
own containers call, such as the login service's, which the firewall would refuse at the server's
address. A database calls no name through the proxy, and gets no entry."""

import pytest

from sds.landlord.created import read_records
from sds.landlord.vendors import HostEntry
from tests.landlord.creates.conftest import (
    APPS_PROXY,
    ASKS,
    B_APPS_PROXY,
    INSTANCE_PROXY,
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


def test_a_change_manager_reaches_the_login_service_through_the_proxy_and_no_apps_name(creating):
    path, body = ASKS["change manager"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    assert entries(created) == (HostEntry("id.example.test", INSTANCE_PROXY),)


def test_a_database_gets_no_entry_and_needs_no_address(creating):
    creating.launches.docker.networks_.clear()
    path, body = ASKS["database"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    given = [each for part in created.given if isinstance(part, tuple) for each in part]
    assert not any(isinstance(each, HostEntry) for each in given)


@pytest.mark.parametrize("kind", ["app", "change manager"])
def test_a_subnet_it_cant_read_is_couldnt_check_and_creates_nothing(creating, kind):
    creating.launches.docker.networks_.clear()
    path, body = ASKS[kind]
    assert creating.ask(path, body())[0] == 503
    assert creating.hosting.created == []
    assert read_records(creating.launches.journal).whole == {}


def test_a_name_added_to_the_list_is_served_at_the_next_ask_with_no_restart(creating):
    path, body = ASKS["app"]
    asked = body(domains=["new-a.example.test"])
    assert creating.ask(path, asked)[0] == 403
    listed = creating.paths["clients"].read_text()
    added = '"web-a.example.test", "new-a.example.test"'
    creating.paths["clients"].write_text(listed.replace('"web-a.example.test"', added))
    assert creating.ask(path, asked)[0] == 200
    [created] = creating.hosting.created
    assert {each.name for each in entries(created)} == {"web-a.example.test", "new-a.example.test"}
