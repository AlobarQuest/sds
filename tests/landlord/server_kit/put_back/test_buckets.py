"""The landlord's buckets file and R2 credentials, which the kit makes from `[backups]`."""

import re
import tomllib
from pathlib import Path

import pytest
from kit_backups import LANDLORDS_CREDENTIAL, BackupPlace, buckets_file
from kit_derived import read_settings
from kit_settings import OPTIONAL_READERS

from sds.landlord.backup_settings import Bucket, read_buckets, read_landlords_bucket
from tests.landlord.server_kit.conftest import BUCKETS_FILE, EXAMPLE, SECRETS
from tests.landlord.server_kit.put_back.test_rule_21 import landlord_of
from tests.landlord.server_kit.test_rule_20 import refused

PLACES = {"client": BackupPlace("made-up-client"), "landlord": BackupPlace("made-up-landlord")}


def test_a_run_places_both_credentials_and_then_the_file_the_landlord_reads(whole, tmp_path):
    files = whole.server.boxes[landlord_of(whole)].files
    path = tmp_path / "buckets.toml"
    path.write_bytes(files[BUCKETS_FILE][0])
    client, own = Path("/run/sds/r2-testclient"), Path("/run/sds/landlord-r2")
    assert read_buckets(path) == {"testclient": Bucket("made-up-client", client)}
    landlords = read_landlords_bucket(path)
    assert landlords is not None and landlords.bucket == Bucket("made-up-landlord", own)
    for whose, at in (("client", client), ("landlord", own)):
        halves = (f"{whose}_bucket_access_key_id", f"{whose}_bucket_secret_access_key")
        assert files[str(at)][0].decode() == ":".join(SECRETS[name] for name in halves)


def test_with_none_given_the_file_a_person_made_is_left(world):
    world.run()
    files = world.server.boxes[landlord_of(world)].files
    assert files[BUCKETS_FILE][0] == world.server.persons_files[BUCKETS_FILE]


def test_another_clients_bucket_stays_in_the_file():
    held = b'[clients.other]\nbucket = "others"\ncredential = "/run/sds/others"\n'
    text = buckets_file(held, PLACES, "testclient")
    assert text is not None
    listed = tomllib.loads(text)
    assert listed["clients"]["other"]["bucket"] == "others"
    assert listed["clients"].keys() == {"other", "testclient"}
    assert buckets_file(text.encode(), PLACES, "testclient") is None


def test_a_client_of_any_name_never_has_the_landlords_own_credential():
    text = buckets_file(None, PLACES, "landlord") or ""
    assert text.count(LANDLORDS_CREDENTIAL) == 1


@pytest.mark.parametrize("held", [b"not toml [", b'[clients.other]\nbucket = "made-up-client"\n'])
def test_a_file_that_cant_be_changed_stops_the_run_and_is_left(whole, held):
    files = whole.server.boxes[landlord_of(whole)].files
    files[BUCKETS_FILE] = (held, 0o600, (0, 0))
    code, lines, changes = whole.run()
    assert (code, changes, lines[-1]["at"]) == (1, [], "landlord's secrets")
    assert files[BUCKETS_FILE][0] == held


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        ('"made-up-client"', '"Not A Bucket"', "backups.client.bucket"),
        ('"made-up-client"', '"made-up-landlord"', "the same bucket"),
        ("[backups.client]", "[backups.somebody]", "backups.somebody"),
        ("[backups.client]", "[backups.client]\nmore = 1", "backups.client.more"),
        ('0000000201"', '0000000201x"', "backups.client.access_key_id"),
        ("/var/lib/sds-landlord/buckets.toml", "/elsewhere/buckets.toml", "backups: "),
        ("/var/lib/sds-landlord/buckets.toml", "/var/lib/sds-landlord/clients.toml", "backups: "),
        ("landlord/buckets.toml", "landlord/testclient-credential", "backups: "),
        ("[server]\n", "[server]\nput_back_every = 5\n", "server.put_back_every"),
        ("[secrets]\n", "[secrets]\nsomething = 1\n", "secrets.something"),
    ],
)
def test_rule_20_a_bad_optional_setting_is_refused_by_name(changed_settings, old, new, named):
    problems = refused(changed_settings((old, new), optional=True))
    assert any(named in each for each in problems), problems


def test_rule_20_half_a_credential_is_refused(changed_settings):
    half = 'secret_access_key = "00000000-0000-4000-8000-000000000202"\n'
    [problem] = refused(changed_settings((half, ""), optional=True))
    assert problem.startswith("backups.client: ")


def test_a_credential_a_person_placed_keeps_its_path_until_the_ids_are_given():
    held = b'[clients.testclient]\nbucket = "older"\ncredential = "/run/sds/by-hand"\n'
    listed = tomllib.loads(buckets_file(held, PLACES, "testclient") or "")
    mine = {"bucket": "made-up-client", "credential": "/run/sds/by-hand"}
    assert listed["clients"]["testclient"] == mine
    ids = {"client": BackupPlace("made-up-client", "a", "b")}
    listed = tomllib.loads(buckets_file(held, ids, "testclient") or "")
    assert listed["clients"]["testclient"]["credential"] == "/run/sds/r2-testclient"


def test_rule_20_a_buckets_path_that_isnt_text_is_refused_by_name(changed_settings):
    path = '"/var/lib/sds-landlord/buckets.toml"'
    assert any("BACKUP_BUCKETS" in each for each in refused(changed_settings((path, "5"))))


@pytest.mark.parametrize("held", [b"clients = 5\n", b"[clients]\nother = 5\n", b"landlord = 5\n"])
def test_a_buckets_file_that_isnt_tables_is_refused(held):
    with pytest.raises(ValueError, match="tables"):
        buckets_file(held, PLACES, "testclient")


def test_each_optional_setting_the_example_shows_is_read_once_its_uncommented(changed_settings):
    shown = [
        line
        for line in EXAMPLE.read_text().splitlines()
        if re.match(r"# (\[backups\.|\w+ = \"(0000|made-up)|put_back_every = )", line)
    ]
    settings = read_settings(changed_settings(*((line, line[2:]) for line in shown)))
    declared = {name for each in OPTIONAL_READERS.values() for name in each}
    assert declared <= {line[2:].split(" = ")[0] for line in shown}
    assert settings.backups.keys() == {"client", "landlord"}
    assert settings.put_back_every == 60 and "instance_heartbeat_address" in settings.secrets
