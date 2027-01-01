"""The landlord's onboarding asks: create a member's app, its database, and the client's Change
Manager, each on the asking client's own network, within its share, recorded against the client in
the landlord's journal, and then on the client's list for the later asks."""

import json

import pytest

from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.landlord.app_sources import own_app
from sds.landlord.create_asks import SETTLE
from sds.landlord.created import read_records
from sds.landlord.vendors import HostEntry, NewResource
from tests.landlord.conftest import COMMIT
from tests.landlord.creates.conftest import (
    ASKS,
    CHANGE_MANAGER_IMAGE,
    INSTANCE_PROXY,
    POSTGRES_IMAGE,
    app_body,
    change_manager_body,
    database_body,
)


def test_a_member_app_is_created_from_the_clients_repository_on_its_apps_network(creating):
    status, body = creating.ask(ASKS["app"][0], app_body())
    assert (status, json.loads(body)) == (200, {"resource": "a-new-app"})
    [created] = creating.hosting.created
    assert created.kind == "app"
    assert created.new == NewResource(
        name="a-new-app",
        project="projecta",
        environment="production",
        server="serverone",
        destination="destinationa1",
        cpu_millicores=500,
        memory_mib=256,
    )
    own = own_app(creating.launches.journal, "client-a", "a-new-app")
    assert own is not None
    assert created.given[:-1] == (
        own.image_name,
        3000,
        ("web-a.example.test",),
    )


def test_a_database_is_created_from_the_listed_image_on_the_apps_network(creating):
    status, body = creating.ask(ASKS["database"][0], database_body())
    assert (status, json.loads(body)) == (200, {"resource": "a-new-database"})
    [created] = creating.hosting.created
    assert (created.kind, created.new.destination, created.given) == (
        "database",
        "destinationa1",
        (POSTGRES_IMAGE,),
    )


LOGIN = (HostEntry("id.example.test", INSTANCE_PROXY),)


def test_change_manager_is_created_from_the_listed_image_on_the_instance_network(creating):
    status, body = creating.ask(ASKS["change manager"][0], change_manager_body())
    assert (status, json.loads(body)) == (200, {"resource": "a-change-manager"})
    [created] = creating.hosting.created
    assert (created.kind, created.new.destination, created.given) == (
        "image-app",
        "destinationa2",
        (CHANGE_MANAGER_IMAGE, 8000, ("change-manager-a.example.test",), LOGIN),
    )


def test_a_created_app_is_on_the_clients_list_for_the_later_asks(creating):
    creating.ask(ASKS["app"][0], app_body())
    deploy = {"resource": "a-new-app", "commit": COMMIT}
    # This landlord has no build limits set, so it builds nothing for the app it knows.
    assert creating.ask(DEPLOY_PATH, deploy)[0] == 503
    assert creating.ask(DEPLOY_PATH, deploy, client="client-b")[0] == 403


def test_a_name_not_created_is_still_refused_for_a_later_ask(creating):
    creating.ask(ASKS["app"][0], app_body())
    assert creating.ask(DEPLOY_PATH, {"resource": "never-created", "commit": COMMIT})[0] == 403


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_the_journal_records_each_create(creating, kind):
    path, body = ASKS[kind]
    creating.ask(path, body())
    [recorded] = read_records(creating.launches.journal).whole.values()
    assert recorded["client"] == "client-a"
    assert recorded["uuid"] == creating.hosting.created[0].uuid
    assert (recorded["cpu_millicores"], recorded["memory_mib"]) == (
        body()["cpu_millicores"],
        body()["memory_mib"],
    )


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_a_create_past_the_clients_share_is_refused_and_creates_nothing(creating, kind):
    path, body = ASKS[kind]
    status, reply = creating.ask(path, body(cpu_millicores=4001))
    assert (status, json.loads(reply)) == (403, {"refused": "over_share"})
    assert creating.hosting.created == []


def test_created_resources_count_against_the_share(creating):
    assert creating.ask(ASKS["app"][0], app_body(memory_mib=8000))[0] == 200
    status, reply = creating.ask(ASKS["database"][0], database_body(memory_mib=193))
    assert (status, json.loads(reply)) == (403, {"refused": "over_share"})


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_a_client_with_no_hosting_listed_creates_nothing(creating, kind):
    text = creating.paths["clients"].read_text()
    creating.paths["clients"].write_text(text.split("[clients.client-a.hosting]")[0])
    path, body = ASKS[kind]
    assert creating.ask(path, body()) == (503, b"")
    assert creating.hosting.created == []


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_a_create_coolify_refuses_outright_frees_its_name_and_share(creating, kind):
    path, body = ASKS[kind]
    creating.hosting.refusing_creates = True
    assert creating.ask(path, body(memory_mib=8192)) == (503, b"")
    assert read_records(creating.launches.journal).whole == {}
    creating.hosting.refusing_creates = False
    assert creating.ask(path, body(memory_mib=8192))[0] == 200
    assert len(creating.hosting.created) == 1


def test_a_create_whose_end_is_unknown_holds_its_name_and_share_until_asked_again(creating, capfd):
    creating.hosting.failing_creates = True
    assert creating.ask(ASKS["app"][0], app_body(memory_mib=8000)) == (503, b"")
    creating.hosting.failing_creates = False
    status, reply = creating.ask(ASKS["database"][0], database_body(memory_mib=193))
    assert (status, json.loads(reply)) == (403, {"refused": "over_share"})
    creating.launches.now.move(SETTLE.total_seconds() + 1)
    assert creating.ask(ASKS["app"][0], app_body(memory_mib=8000))[0] == 200
    assert len(creating.hosting.created) == 1


@pytest.mark.parametrize(
    "body",
    [
        app_body(port=0),
        app_body(port=65536),
        app_body(branch="-main"),
        app_body(branch="a..b"),
        app_body(cpu_millicores=0),
        app_body(memory_mib="256"),
        app_body(resource="Not-A-Name"),
        app_body(repository="made-up-owner/a-web"),
        {key: value for key, value in app_body().items() if key != "branch"},
        app_body(extra=1),
        app_body(domains=[]),
        app_body(domains=["http://web-a.example.test"]),
        app_body(domains=["https://web-a.example.test"]),
        app_body(domains="web-a.example.test"),
    ],
)
def test_an_app_ask_not_of_the_contracts_shape_is_400(creating, body):
    assert creating.ask(ASKS["app"][0], body) == (400, b"")
    assert creating.hosting.created == []


@pytest.mark.parametrize(
    "path, body",
    [
        (ASKS["database"][0], database_body(image=POSTGRES_IMAGE)),
        (ASKS["change manager"][0], change_manager_body(port=True)),
        (ASKS["change manager"][0], change_manager_body(domains=["http://cm.example.test"])),
    ],
)
def test_a_database_or_change_manager_ask_not_of_the_contracts_shape_is_400(creating, path, body):
    assert creating.ask(path, body) == (400, b"")


def test_a_created_folder_that_cant_be_listed_is_couldnt_check(creating, tmp_path):
    creating.ask(ASKS["app"][0], app_body())
    folder = tmp_path / "state" / "created"
    folder.chmod(0)
    try:
        assert creating.ask(ASKS["database"][0], database_body()) == (503, b"")
        assert creating.ask(DEPLOY_PATH, {"resource": "a-web-app", "commit": COMMIT})[0] == 503
    finally:
        folder.chmod(0o700)


def test_a_create_that_made_nothing_leaves_no_source_of_the_app(creating, tmp_path):
    creating.hosting.refusing_creates = True
    assert creating.ask(ASKS["app"][0], app_body())[0] == 503
    assert list(tmp_path.rglob("app-sources/*.json")) == []
