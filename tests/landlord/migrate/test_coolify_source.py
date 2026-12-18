"""The Coolify adapter's read of an app's source and settings: each reply is checked before it's
used (rule 30), a preview's variable and one not for the running container are left out, and a
failure never holds Coolify's text or a value."""

import pytest

from sds.landlord.coolify import Coolify
from sds.landlord.vendors import AppBranch, AppSource, VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound

HOST = "coolify.example.test"
MARKER = "zz-coolify-marker"


def coolify(sender):
    return Coolify(HOST, Placed("made-up-coolify-token"), outbound(sender))


def source(**changed):
    given = {
        "uuid": "appuuida1",
        "build_pack": "dockerfile",
        "git_repository": "made-up-owner/a-web",
        "base_directory": "/web",
        "dockerfile_location": "/Dockerfile",
        "git_branch": "main",
    }
    return json_reply(200, given | changed)


def test_an_apps_source_is_read_from_the_one_application():
    sender = FakeSender(source())
    assert coolify(sender).app_source("appuuida1") == AppSource(
        AppBranch("made-up-owner/a-web", "main"), "web", "Dockerfile"
    )
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("GET", f"https://{HOST}/api/v1/applications/appuuida1")


def test_an_app_built_from_the_repositorys_root_has_no_folder():
    assert coolify(FakeSender(source(base_directory="/"))).app_source("appuuida1").folder == ""


@pytest.mark.parametrize(
    "changed",
    [
        {"build_pack": "nixpacks"},
        {"git_repository": f"https://github.com/{MARKER}"},
        {"base_directory": "web"},
        {"base_directory": "/web/../.."},
        {"dockerfile_location": "/"},
        {"dockerfile_location": None},
        {"git_branch": None},
        {"git_branch": f"{MARKER}..main"},
    ],
)
def test_a_source_not_of_its_shape_fails(changed):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(source(**changed))).app_source("appuuida1")
    assert MARKER not in str(failed.value)


def test_an_apps_settings_are_its_running_containers_variables():
    variables = [
        {"key": "DATABASE_URL", "value": "postgres://{{x}}", "real_value": "postgres://made-up"},
        {"key": "THEME", "value": "dark"},
        {"key": "PREVIEW_ONLY", "value": "p", "is_preview": True},
        {"key": "BUILD_ONLY", "value": "b", "is_runtime": False},
        {"key": "EMPTY", "value": ""},
        {"key": "UNRESOLVED", "value": "kept", "real_value": None},
    ]
    sender = FakeSender(json_reply(200, variables))
    settings = coolify(sender).app_settings("appuuida1")
    assert settings.values == {
        "DATABASE_URL": "postgres://made-up",
        "THEME": "dark",
        "EMPTY": "",
        "UNRESOLVED": "kept",
    }
    assert sender.sent[0].url == f"https://{HOST}/api/v1/applications/appuuida1/envs"


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(200, {"key": "THEME"}),
        json_reply(200, [{"key": "THEME", "value": MARKER}, {"key": "THEME", "value": MARKER}]),
        json_reply(200, [{"key": "not a name", "value": MARKER}]),
        json_reply(200, [{"key": "THEME", "value": None}]),
        json_reply(200, ["THEME"]),
        json_reply(500, {"message": MARKER}),
    ],
)
def test_settings_not_of_their_shape_fail_without_a_value(reply):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(reply)).app_settings("appuuida1")
    assert MARKER not in str(failed.value)
