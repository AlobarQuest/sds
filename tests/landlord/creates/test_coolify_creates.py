"""The Coolify adapter's creates: each posts one new resource, placed in the client's project,
environment, server, and destination with its limits, and gives back the uuid Coolify made. Its
sender is a fake, so nothing reaches Coolify."""

import json
from ipaddress import IPv4Address

import pytest

from sds.landlord.vendors import HostEntry, NewResource, VendorFailed
from tests.landlord.conftest import FakeSender, json_reply
from tests.landlord.creates.conftest import CHANGE_MANAGER_IMAGE, POSTGRES_IMAGE
from tests.landlord.test_coolify import HOST, TOKEN, coolify

NEW = NewResource(
    name="a-new-app",
    project="projecta",
    environment="production",
    server="serverone",
    destination="destinationa1",
    cpu_millicores=1500,
    memory_mib=256,
)
PLACED = {
    "name": "a-new-app",
    "project_uuid": "projecta",
    "environment_name": "production",
    "server_uuid": "serverone",
    "destination_uuid": "destinationa1",
    "limits_cpus": "1.5",
    "limits_memory": "256m",
}
HOSTS = (
    HostEntry("landlord.example.test", IPv4Address("10.240.250.2")),
    HostEntry("change-manager.example.test", IPv4Address("10.240.250.2")),
)
RUN_OPTIONS = {
    "custom_docker_run_options": "--add-host landlord.example.test:10.240.250.2"
    " --add-host change-manager.example.test:10.240.250.2"
}


def test_an_app_is_created_from_the_repository_through_the_github_app():
    sender = FakeSender(json_reply(201, {"uuid": "madeapp1", "domains": "made-up"}))
    assert coolify(sender).create_app(NEW, "githubappone", "owner/a-web", "main", 3000, HOSTS) == (
        "madeapp1"
    )
    [sent] = sender.sent
    assert (sent.method, sent.url) == (
        "POST",
        f"https://{HOST}/api/v1/applications/private-github-app",
    )
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"
    assert (
        json.loads(sent.body)
        == PLACED
        | {
            "github_app_uuid": "githubappone",
            "git_repository": "owner/a-web",
            "git_branch": "main",
            "build_pack": "dockerfile",
            "ports_exposes": "3000",
            "instant_deploy": False,
        }
        | RUN_OPTIONS
    )


def test_a_database_is_created_as_postgres_from_the_image_and_started():
    sender = FakeSender(json_reply(200, {"uuid": "madedb1"}))
    assert coolify(sender).create_database(NEW, POSTGRES_IMAGE) == "madedb1"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}/api/v1/databases/postgresql")
    assert json.loads(sent.body) == PLACED | {
        "image": POSTGRES_IMAGE,
        "is_public": False,
        "instant_deploy": True,
    }


def test_an_image_app_is_created_from_the_image_by_its_digest_and_started():
    sender = FakeSender(json_reply(201, {"uuid": "madecm1"}))
    assert coolify(sender).create_image_app(NEW, CHANGE_MANAGER_IMAGE, 8000, HOSTS) == "madecm1"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}/api/v1/applications/dockerimage")
    name, digest = CHANGE_MANAGER_IMAGE.split("@")
    assert (
        json.loads(sent.body)
        == PLACED
        | {
            "docker_registry_image_name": name,
            "docker_registry_image_tag": digest,
            "ports_exposes": "8000",
            "instant_deploy": True,
        }
        | RUN_OPTIONS
    )


def test_a_token_not_placed_creates_nothing_and_sends_nothing():
    sender = FakeSender()
    with pytest.raises(VendorFailed):
        coolify(sender, token=None).create_database(NEW, POSTGRES_IMAGE)
    assert sender.sent == []
