"""Rule 18, for a client's record on the landlord's list: no name or uuid of a record stands for
anything else there, or for what the landlord created, so an ask never reaches a record by another
client's name or another kind's. A clash that's there anyway refuses the clients in it and no other.
And being a record opens the backup ask and the change of its role's password alone: every other
ask that names a resource refuses it, even from the record's own client, and no vendor is asked."""

import json
import re

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_backup import BACKUP_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.identity_and_secrets.landlord_logs import LOGS_PATH
from sds.identity_and_secrets.landlord_migrate import MIGRATE_PATH
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_replies import is_the_refusal
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.landlord.client_list import KEPT, good_clients
from sds.landlord.clients import ListError
from sds.landlord.created import DATABASE, created_record
from sds.landlord.journal import JournalError
from sds.landlord.launch_asks import LAUNCH_ASKS
from sds.landlord.server import ASK_PATHS
from sds.landlord.vendors import AppBranch
from tests.landlord.conftest import (
    COMMIT,
    LIST,
    log_lines,
    made_up_credential,
    record_table,
    start_body,
    write_hashes,
)
from tests.landlord.creates.conftest import ASKS as CREATES
from tests.landlord.creates.conftest import hosting_table
from tests.landlord.hosting_asks.conftest import logs_body, restart_body
from tests.landlord.migrate.conftest import migrate_body

RECORD = "client-a-record"
A_VARIABLE = {"resource": RECORD, "name": "MADE_UP", "value": "made-up"}
# The asks that being a record opens.
OPENED = {BACKUP_PATH, ROLE_PASSWORD_PATH}
# Each other ask that takes a resource's name, naming client-a's record.
NAMING_THE_RECORD = {
    GITHUB_TOKEN_PATH: {"resource": RECORD},
    DEPLOY_PATH: {"resource": RECORD, "commit": COMMIT},
    SET_PATH: A_VARIABLE,
    PLACE_PATH: A_VARIABLE | {"name": "made-up"},
    RESTART_PATH: restart_body(resource=RECORD),
    LOGS_PATH: logs_body(resource=RECORD),
    MIGRATE_PATH: migrate_body(resource=RECORD),
    START_PATH: start_body(repository=RECORD),
    **{path: body(resource=RECORD) for path, body in CREATES.values()},
}


# What a problem calls each of a record's keys.
CALLED = {"name": "name", "uuid": "app or database"}
CLIENT_C = """
[clients.client-c.repositories.c-web]
repository = "made-up-owner/c-web"
installation = 303

[clients.client-c.apps]
c-web-app = "appuuidc1"
"""


def listed(text, created=None):
    return good_clients(text.encode(), created or {}, ())


@pytest.fixture
def recorded(landlord):
    """The running landlord, with client-a's record on its list."""
    landlord.paths["clients"].write_text(LIST + hosting_table("client-a", "a") + record_table())
    return landlord


def test_rule_18_every_ask_that_names_a_resource_is_tried_here():
    # The other launch asks name a launch.
    others = set(LAUNCH_ASKS) - {START_PATH}
    assert set(NAMING_THE_RECORD) == ASK_PATHS - others - OPENED


@pytest.mark.parametrize("path", sorted(NAMING_THE_RECORD))
def test_rule_18_being_a_record_opens_no_ask_but_those_two(recorded, path):
    status, reply = recorded.ask(path, NAMING_THE_RECORD[path])
    assert (status, is_the_refusal(reply)) == (403, True)
    hosting, docker = recorded.hosting, recorded.launches.docker
    assert (hosting.deployed, hosting.variables, hosting.restarted) == ([], [], [])
    assert (hosting.logs_read, recorded.tokens.asked) == ([], [])
    assert (docker.executed, docker.containers_) == ([], {})


def test_rule_18_a_migration_never_takes_the_record_for_its_app(recorded):
    status, reply = recorded.ask(MIGRATE_PATH, migrate_body(app=RECORD, resource=RECORD))
    assert (status, is_the_refusal(reply)) == (403, True)


@pytest.mark.parametrize(
    ("changed", "other"),
    [
        ({"name": "a-web"}, "clients.client-a.repositories.a-web"),
        ({"name": "a-web-app"}, "clients.client-a.apps.a-web-app"),
        ({"name": "client-a-apps"}, "clients.client-a.hosting.apps_network"),
        ({"name": "client-a-instance"}, "clients.client-a.hosting.instance_network"),
        ({"name": "b-web-app"}, "clients.client-b.apps.b-web-app"),
        ({"uuid": "appuuida1"}, "clients.client-a.apps.a-web-app"),
        ({"uuid": "appuuidb1"}, "clients.client-b.apps.b-web-app"),
    ],
)
def test_rule_18_a_record_that_is_also_another_resource_is_refused(changed, other):
    [key] = changed
    with pytest.raises(ListError) as refused:
        listed(LIST + hosting_table("client-a", "a") + record_table(**changed))
    assert refused.value.problems == (
        f"clients.client-a.record.{key}: it's the same {CALLED[key]} as {other}",
    )


@pytest.mark.parametrize("key", ["name", "uuid"])
def test_rule_18_two_clients_never_have_one_record(key):
    same = re.findall(rf'{key} = "(.*)"', record_table())[0]
    with pytest.raises(ListError) as refused:
        listed(LIST + record_table() + record_table("client-b", **{key: same}))
    assert refused.value.problems == (
        f"clients.client-b.record.{key}: it's the same {CALLED[key]} as "
        f"clients.client-a.record.{key}",
    )


# What the landlord created that's client-a's record too: for whom, its name, its uuid, and the
# record's key that says so. One is for a client no longer listed.
CREATED_TOO = [
    ("client-a", RECORD, "dbuuida1", "name"),
    ("client-a", RECORD, None, "name"),
    ("client-a", "a-database", "recorduuida1", "uuid"),
    ("client-b", "b-database", "recorduuida1", "uuid"),
    ("client-gone", "b-database", "recorduuida1", "uuid"),
]


@pytest.mark.parametrize(("client", "name", "uuid", "key"), CREATED_TOO)
def test_rule_18_a_record_that_is_also_what_the_landlord_created_is_refused(
    client, name, uuid, key
):
    created = {name: created_record(client, DATABASE, uuid, 1, 1)}
    with pytest.raises(ListError) as refused:
        listed(LIST + record_table(), created)
    assert refused.value.problems == (
        f"clients.client-a.record.{key}: it's the same {CALLED[key]} as the landlord's record of "
        f"{name}, for {client}",
    )


@pytest.fixture
def clashing(recorded):
    """Writes the landlord's own record of a create, as an older journal put back holds it, and adds
    client-c to the list, whose app and record are its own."""

    def write(client, name, uuid):
        path = recorded.paths["clients"]
        path.write_text(path.read_text() + CLIENT_C + record_table("client-c"))
        recorded.credentials["client-c"] = made_up_credential()
        write_hashes(recorded.paths["hashes"], recorded.credentials)
        recorded.hosting.branches["appuuidc1"] = AppBranch("made-up-owner/c-web", "main")
        # An ask reads the list while it's good, so it's kept as the last good one.
        assert deploys(recorded, "client-c") == 202
        made = created_record(client, DATABASE, uuid, 1, 1)
        recorded.launches.journal.write_created(name, made)

    return write


def deploys(landlord, client):
    """The status of `client`'s ask to deploy its own app."""
    app = {"client-a": "a-web-app", "client-b": "b-web-app", "client-c": "c-web-app"}[client]
    return landlord.ask(DEPLOY_PATH, {"resource": app, "commit": COMMIT}, client=client)[0]


@pytest.mark.parametrize("kept", [True, False], ids=["a last good list", "none kept"])
@pytest.mark.parametrize(("client", "name", "uuid", "key"), CREATED_TOO)
def test_rule_18_a_clash_refuses_the_clients_in_it_with_a_reason_and_no_other(
    clashing, recorded, capsys, client, name, uuid, key, kept
):
    clashing(client, name, uuid)
    if not kept:
        (recorded.paths["clients"].parent / "state" / KEPT).unlink()
    capsys.readouterr()
    refused = {"client-a", client} - {"client-gone"}
    for each in ("client-a", "client-b", "client-c"):
        assert deploys(recorded, each) == (503 if each in refused else 202)
    asks = [line for line in log_lines(capsys.readouterr()) if "status" in line]
    for line in asks:
        in_it = f"clients.client-a.record.{key}: " in line.get("reason", "")
        assert in_it == (line["client"] in refused)
    status, reply = recorded.ask("/health/ready", None, method="GET", credential="")
    assert (status, json.loads(reply)["list"]) == (503, "failed")


def test_rule_18_no_ask_reaches_a_record_that_is_also_another_clients_database(clashing, recorded):
    clashing("client-b", "b-database", "recorduuida1")
    for client, resource in (("client-a", RECORD), ("client-b", "b-database")):
        body = {"resource": resource, "ask_id": "made-up-backup"}
        assert recorded.ask(BACKUP_PATH, body, client=client) == (503, b"")
    assert recorded.launches.docker.executed == []


def test_rule_18_another_clients_create_goes_on_beside_a_clash_but_never_takes_a_name_in_it(
    clashing, recorded
):
    clashing("client-b", "b-database", "recorduuida1")
    clients = recorded.served.clients
    clients.write_created("c-database", created_record("client-c", DATABASE, "dbuuidc1", 1, 1))
    assert clients.read()["client-c"].databases == {"c-database": "dbuuidc1"}
    assert RECORD in {name for each in clients.read().values() for name in each.names()}
    for name, uuid in ((RECORD, "dbuuidc2"), ("c-other", "recorduuida1")):
        with pytest.raises(JournalError) as refused:
            clients.write_created(name, created_record("client-c", DATABASE, uuid, 1, 1))
        assert f"the landlord's record of {name}, for client-c" in str(refused.value)
