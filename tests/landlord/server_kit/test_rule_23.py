"""Rule 23, the kit's part: a secret goes from Bitwarden to a command's standard input or to a file
only its container's user can read. None is in the kit's output, on a command line, in a settings
file, or in anything Coolify is sent."""

import json

import pytest
from kit import HeldToken
from kit_derived import read_settings
from kit_run import StopRun
from kit_secrets import read_secrets
from kit_server import Server

from sds.identity_and_secrets.values import SecretValue
from sds.landlord.vendors import VendorFailed
from tests.fakes.bitwarden.conftest import FakeSdk, a_token, secret
from tests.landlord.server_kit.conftest import SDS_OWNER, SECRETS

CREDENTIAL = "/run/sds/landlord-credential"
# The secrets every settings file gives.
NAMES = (
    "coolify_token",
    "github_app_key",
    "instance_token",
    "record_owner_password",
    "record_password",
    "change_manager_credential",
)


def test_rule_23_no_secret_is_printed_on_a_command_line_or_sent_to_coolify(world):
    code, lines, changes = world.run()
    assert code == 0
    issued = world.server.boxes["testclient-instance"].files[CREDENTIAL][0].decode()
    command_lines = [command for command, _ in world.server.commands]
    written = [path.read_text() for path in world.kit.root.rglob("*") if path.is_file()]
    seen = json.dumps([lines, changes, command_lines, world.coolify.sent, written])
    for value in (*SECRETS.values(), issued):
        assert value not in seen
    given = "".join(text or "" for _, text in world.server.commands)
    assert SECRETS["record_owner_password"] in given and SECRETS["record_password"] in given


def test_rule_23_each_placed_secret_is_its_containers_users_alone(world):
    world.run()
    [landlord] = world.server.named("landlord-")
    [change_manager] = [name for name in world.server.boxes if "-20261222T" in name]
    placed = {
        (landlord, "/run/sds/github-app-key"): SECRETS["github_app_key"],
        (landlord, "/run/sds/coolify-token"): SECRETS["coolify_token"],
        ("testclient-instance", "/run/sds/bitwarden-token"): SECRETS["instance_token"],
        (change_manager, "/run/sds/change-manager-credential"): SECRETS[
            "change_manager_credential"
        ],
    }
    for (container, path), value in placed.items():
        assert world.server.boxes[container].files[path] == (value.encode(), 0o400, SDS_OWNER)
    _, mode, owner = world.server.boxes["testclient-instance"].files[CREDENTIAL]
    assert (mode, owner) == (0o400, SDS_OWNER)
    for box in world.server.boxes.values():
        for path, (data, _, _) in box.files.items():
            if not path.startswith("/run/sds/"):
                assert not any(value.encode() in data for value in SECRETS.values()), path


def test_rule_23_the_credentials_first_copy_is_removed(world):
    world.run()
    [landlord] = world.server.named("landlord-")
    assert any("issue_credential" in " ".join(each) for each in world.server.executed)
    assert not any(path.endswith("-credential") for path in world.server.boxes[landlord].files)


def test_rule_23_a_command_that_cant_run_is_named_without_what_it_was_given():
    with pytest.raises(VendorFailed) as failed:
        Server("/made-up.sock").run(["made-up-command-that-isnt-there"], "made-up-secret")
    assert "made-up-secret" not in str(failed.value)
    assert "FileNotFoundError" in str(failed.value)


def test_rule_23_the_held_token_shows_nothing():
    assert "made-up" not in repr(HeldToken(SecretValue("made-up-coolify-token")).read())


@pytest.fixture
def bitwarden(world, tmp_path, changed_settings):
    """The kit's settings with its token placed, and a Bitwarden that holds every secret."""
    token = tmp_path / "kit-token"
    token.write_text(a_token().reveal())
    token.chmod(0o400)
    settings = read_settings(changed_settings(("/root/sds-kit-token", str(token))))
    given, instance = settings.secrets, settings.instance
    ours, clients = given["landlord_project"], instance["bitwarden_sds_project"]
    ids = {
        "coolify_token": (given["coolify_token"], ours),
        "github_app_key": (given["github_app_key"], ours),
        "instance_token": (given["instance_token"], ours),
        "record_owner_password": (given["record_owner_password"], clients),
        "record_password": (instance["record_password_secret"], clients),
        "change_manager_credential": (instance["change_manager_credential_secret"], clients),
    }
    organization = instance["bitwarden_organization"]

    def hold(name, value, project=None):
        secret_id, own = ids[name]
        sdk.replies[secret_id] = secret(secret_id, organization, project or own, value)

    sdk = FakeSdk()
    for name in NAMES:
        hold(name, SECRETS[name])
    return settings, sdk, hold, token


def test_rule_23_each_secret_is_read_by_its_id_from_its_project(bitwarden):
    settings, sdk, _, _ = bitwarden
    held = read_secrets(settings, NAMES, lambda *_: sdk)
    assert {name: value.reveal() for name, value in held.items()} == {
        name: SECRETS[name] for name in NAMES
    }


def stop_of(settings, sdk):
    with pytest.raises(StopRun) as stop:
        read_secrets(settings, NAMES, lambda *_: sdk)
    return stop.value


def test_rule_23_no_token_is_a_persons_step(bitwarden):
    settings, sdk, _, token = bitwarden
    token.unlink()
    stop = stop_of(settings, sdk)
    assert str(token) in stop.person and sdk.calls == []


def test_rule_23_a_token_others_can_read_is_a_persons_step(bitwarden):
    settings, sdk, _, token = bitwarden
    token.chmod(0o444)
    assert stop_of(settings, sdk).person and sdk.calls == []


def test_rule_23_a_password_psql_would_have_to_quote_is_failed_without_its_value(bitwarden):
    settings, sdk, hold, _ = bitwarden
    hold("record_password", "it's-a-made-up-password-with-a-quote")
    stop = stop_of(settings, sdk)
    assert "record_password" in stop.reason and "made-up" not in stop.reason


def test_rule_23_a_secret_in_another_project_isnt_used(bitwarden):
    settings, sdk, hold, _ = bitwarden
    hold("github_app_key", SECRETS["github_app_key"], "00000000-0000-4000-8000-0000000000ff")
    stop = stop_of(settings, sdk)
    assert "github_app_key" in stop.reason and SECRETS["github_app_key"] not in stop.reason


def test_rule_23_a_secret_bitwarden_doesnt_hold_is_a_persons_step(bitwarden):
    settings, sdk, _, _ = bitwarden
    del sdk.replies[settings.secrets["coolify_token"]]
    stop = stop_of(settings, sdk)
    assert "coolify_token" in stop.reason and "coolify_token" in stop.person
