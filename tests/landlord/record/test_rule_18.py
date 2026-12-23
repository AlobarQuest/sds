"""Rule 18, for a client's record on the landlord's list: no name or uuid of a record stands for
anything else there, so an ask never reaches a record by another client's name or another kind's;
and being a record opens the backup ask alone. Every other ask that names a resource refuses it,
even from the record's own client, and no vendor is asked."""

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
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.landlord.clients import ListError, clients_from
from sds.landlord.created import DATABASE, created_record, with_created
from sds.landlord.launch_asks import LAUNCH_ASKS
from sds.landlord.server import ASK_PATHS
from tests.landlord.conftest import COMMIT, LIST, log_lines, record_table, start_body
from tests.landlord.creates.conftest import ASKS as CREATES
from tests.landlord.creates.conftest import hosting_table
from tests.landlord.hosting_asks.conftest import logs_body, restart_body
from tests.landlord.migrate.conftest import migrate_body

RECORD = "client-a-record"
A_VARIABLE = {"resource": RECORD, "name": "MADE_UP", "value": "made-up"}
# Each ask that takes a resource's name but the backup's, naming client-a's record.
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


def listed(text):
    return clients_from(text.encode())


@pytest.fixture
def recorded(landlord):
    """The running landlord, with client-a's record on its list."""
    landlord.paths["clients"].write_text(LIST + hosting_table("client-a", "a") + record_table())
    return landlord


def test_rule_18_every_ask_that_names_a_resource_is_tried_here():
    # The other launch asks name a launch.
    others = set(LAUNCH_ASKS) - {START_PATH}
    assert set(NAMING_THE_RECORD) == ASK_PATHS - others - {BACKUP_PATH}


@pytest.mark.parametrize("path", sorted(NAMING_THE_RECORD))
def test_rule_18_being_a_record_opens_no_ask_but_the_backup(recorded, path):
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
        f"clients.client-a.record.{key}: it's the same {key} as {other}",
    )


@pytest.mark.parametrize("key", ["name", "uuid"])
def test_rule_18_two_clients_never_have_one_record(key):
    same = re.findall(rf'{key} = "(.*)"', record_table())[0]
    with pytest.raises(ListError) as refused:
        listed(LIST + record_table() + record_table("client-b", **{key: same}))
    assert refused.value.problems == (
        f"clients.client-b.record.{key}: it's the same {key} as clients.client-a.record.{key}",
    )


@pytest.mark.parametrize(
    ("client", "name", "uuid", "key"),
    [
        ("client-a", RECORD, "dbuuida1", "name"),
        ("client-a", RECORD, None, "name"),
        ("client-a", "a-database", "recorduuida1", "uuid"),
        ("client-b", "b-database", "recorduuida1", "uuid"),
        ("client-gone", "b-database", "recorduuida1", "uuid"),
    ],
)
def test_rule_18_a_record_that_is_also_what_the_landlord_created_is_refused(
    client, name, uuid, key
):
    created = {name: created_record(client, DATABASE, uuid, 1, 1)}
    with pytest.raises(ListError) as refused:
        with_created(listed(LIST + record_table()), created)
    assert refused.value.problems == (
        f"clients.client-a.record.{key}: it's the same {key} as the landlord's record of {name}, "
        f"for {client}",
    )


def test_rule_18_a_landlord_whose_record_is_also_a_database_answers_no_ask_on_it(recorded, capsys):
    made = created_record("client-b", DATABASE, "recorduuida1", 1, 1)
    recorded.launches.journal.write_created("b-database", made)
    body = {"resource": "b-database", "ask_id": "made-up-backup"}
    assert recorded.ask(BACKUP_PATH, body, client="client-b") == (503, b"")
    [line] = log_lines(capsys.readouterr())
    assert "clients.client-a.record.uuid" in json.dumps(line)
