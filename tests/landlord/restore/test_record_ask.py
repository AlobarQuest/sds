"""The backup ask, given the name of a client's record by that client, in real PostgreSQL: the
database's name is the list's, the manifest is beside the dump, and it's kept a record's own
time."""

import json

import pytest

from sds.identity_and_secrets.landlord_backup import object_key
from sds.landlord.backup_settings import RECORD_RETENTION_DAYS
from sds.landlord.record_manifest import manifest_key
from tests.landlord.conftest import LIST
from tests.landlord.restore.conftest import ASK, CONTAINER, RESOURCE


def test_a_clients_own_ask_backs_up_its_record_with_its_manifest(recording):
    answer = recording.ask()
    assert answer.status == 200, answer.reason
    began = recording.landlord.launches.now()
    key = object_key(RESOURCE, began, ASK)
    assert answer.body["key"] == key
    assert set(recording.objects) == {key, manifest_key(key)}
    [command] = recording.docker.executed
    assert recording.record.name in command
    assert recording.docker.ran_in == [CONTAINER]
    assert "record.entries" in json.loads(recording.objects[manifest_key(key)])["tables"]


def test_a_records_backups_are_kept_30_days_whatever_a_members_are(recording):
    assert RECORD_RETENTION_DAYS == 30
    old, kept = (f"{RESOURCE}/{at}T000000Z.made-up.dump" for at in ("20261114", "20261116"))
    recording.objects[old] = recording.objects[kept] = b"made up"
    assert recording.ask().status == 200
    assert old not in recording.objects and kept in recording.objects


@pytest.mark.parametrize("asked", [("client-b", RESOURCE), ("client-a", "sds-record")])
def test_a_record_not_the_clients_own_by_its_name_is_the_one_refusal(recording, asked):
    client, resource = asked
    answer = recording.ask(resource, client)
    assert (answer.status, answer.body) == (403, {"refused": "not_on_the_list"})
    assert (recording.docker.executed, recording.storage.calls) == ([], [])


def test_a_client_whose_list_gives_no_record_has_none_to_back_up(recording):
    recording.clients.write_text(LIST)
    answer = recording.ask()
    assert (answer.status, recording.docker.executed) == (403, [])
