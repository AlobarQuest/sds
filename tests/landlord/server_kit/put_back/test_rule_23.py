"""Rule 23, the put-back pass's part: a secret goes from Bitwarden to its file and nowhere else, and
only a missing file's is read."""

import json

from sds.landlord.credentials import hash_of
from tests.landlord.server_kit.conftest import SDS_OWNER, SECRETS
from tests.landlord.server_kit.put_back.test_rule_21 import INSTANCE, landlord_of


def seen(world, *said):
    """Everything but the containers' files that a pass writes, says, or runs."""
    commands = [command for command, _ in world.server.commands]
    written = [path.read_text() for path in world.kit.root.rglob("*") if path.is_file()]
    return json.dumps([said, commands, world.coolify.sent, written], default=str)


def test_rule_23_no_value_is_in_a_line_an_argument_or_a_file_on_the_server(whole, monkeypatch):
    given = []
    monkeypatch.setenv("MADE_UP", "set")
    execute = whole.server.execute
    whole.server.execute = lambda *a: given.append(a) or execute(*a)
    whole.redeploy(INSTANCE)
    landlords = whole.server.boxes[landlord_of(whole)].files
    for path in [path for path in landlords if path.startswith("/run/sds/")]:
        del landlords[path]
    said = whole.put_back()
    assert said[0] == 0 and len(said[1]["put_back"]) > 8
    everything = seen(whole, said, given, whole.server.issued_said)
    assert "opt/sds/put-back.last.json" in {
        str(path.relative_to(whole.kit.root)) for path in whole.kit.root.rglob("*")
    }
    credential = whole.server.boxes[INSTANCE].files["/run/sds/landlord-credential"][0].decode()
    assert said[1]["made"] == ["the instance's landlord-credential"]
    for value in (*whole.bitwarden.held.values(), credential, hash_of(credential)):
        assert value not in everything
    for box in whole.server.boxes.values():
        assert credential not in box.environment.values()
    for box in whole.server.boxes.values():
        assert not set(whole.bitwarden.held.values()) & set(box.environment.values())


def test_rule_23_a_secret_of_the_wrong_shape_is_named_without_its_value(whole):
    whole.redeploy(INSTANCE)
    whole.bitwarden.held["instance_heartbeat_address"] = "http://made-up-marker"
    line = whole.put_back()[1]
    assert "instance_heartbeat_address isn't of its shape" in line["reason"]
    assert "made-up-marker" not in json.dumps(line)


def test_rule_23_only_the_missing_files_secrets_are_read(whole):
    files = whole.server.boxes[landlord_of(whole)].files
    del files["/run/sds/r2-testclient"]
    assert whole.put_back()[0] == 0
    names = ["client_bucket_access_key_id", "client_bucket_secret_access_key"]
    assert whole.bitwarden.asked == names
    joined = ":".join(SECRETS[name] for name in names).encode()
    assert files["/run/sds/r2-testclient"] == (joined, 0o400, SDS_OWNER)


def test_rule_23_an_error_nobody_expected_is_said_by_its_type_alone(whole):
    def broken(settings, names):
        raise RuntimeError("made-up-marker")

    whole.redeploy(INSTANCE)
    whole.kit.read_secrets = broken
    code, line, _ = whole.put_back()
    assert (code, line["reason"]) == (3, "it stopped: RuntimeError")


def test_rule_23_the_credential_ends_in_the_instances_file_alone(whole):
    new = whole.redeploy(INSTANCE)
    assert whole.put_back()[0] == 0
    value, mode, owner = new.files["/run/sds/landlord-credential"]
    assert (mode, owner) == (0o400, SDS_OWNER)
    holding = [
        (name, path)
        for name, box in whole.server.boxes.items()
        for path, (data, _, _) in box.files.items()
        if value in data
    ]
    assert holding == [(INSTANCE, "/run/sds/landlord-credential")]
    assert "landlord_credential" not in whole.bitwarden.asked
