"""The Coolify adapter's creates: each posts one new resource, placed in the client's project,
environment, server, and destination with its limits, and gives back the uuid Coolify made. Its
sender is a fake, so nothing reaches Coolify."""

import json
from ipaddress import IPv4Address

import pytest

from sds.landlord.vendors import HostEntry, NewResource, NothingMade, VendorFailed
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
    HostEntry("web-a.example.test", IPv4Address("10.240.250.2")),
    HostEntry("api-a.example.test", IPv4Address("10.240.250.2")),
)
DOMAINS = ("web-a.example.test", "www.web-a.example.test")
# Each domain served over HTTPS by Coolify's proxy, plain HTTP redirected, and none other.
SERVED = {
    "domains": "https://web-a.example.test,https://www.web-a.example.test",
    "is_force_https_enabled": True,
    "autogenerate_domain": False,
    "force_domain_override": False,
}
RUN_OPTIONS = {
    "custom_docker_run_options": "--add-host web-a.example.test:10.240.250.2"
    " --add-host api-a.example.test:10.240.250.2"
}


def test_an_app_is_created_from_the_repository_through_the_github_app():
    sender = FakeSender(json_reply(201, {"uuid": "madeapp1", "domains": "made-up"}))
    assert coolify(sender).create_app(
        NEW, "githubappone", "owner/a-web", "main", 3000, DOMAINS, HOSTS
    ) == ("madeapp1")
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
            "is_auto_deploy_enabled": False,
        }
        | SERVED
        | RUN_OPTIONS
    )


@pytest.mark.parametrize("deploys", [True, False])
def test_whether_a_push_deploys_an_app_is_read_from_its_settings(deploys):
    settings = {"is_auto_deploy_enabled": deploys}
    sender = FakeSender(json_reply(200, {"uuid": "madeapp1", "settings": settings}))
    assert coolify(sender).deploys_on_a_push("madeapp1") is deploys
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("GET", f"https://{HOST}/api/v1/applications/madeapp1")


def test_a_database_is_created_as_postgres_from_the_image_and_started():
    sender = FakeSender(json_reply(201, {"uuid": "madedb1"}))
    assert coolify(sender).create_database(NEW, POSTGRES_IMAGE) == "madedb1"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}/api/v1/databases/postgresql")
    assert json.loads(sent.body) == PLACED | {
        "image": POSTGRES_IMAGE,
        "is_public": False,
        "instant_deploy": True,
    }


LOGIN = (HostEntry("id.example.test", IPv4Address("10.240.251.254")),)


def test_an_image_app_is_created_from_the_image_by_its_digest_and_started():
    sender = FakeSender(json_reply(201, {"uuid": "madecm1"}))
    assert (
        coolify(sender).create_image_app(NEW, CHANGE_MANAGER_IMAGE, 8000, DOMAINS, LOGIN)
        == "madecm1"
    )
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}/api/v1/applications/dockerimage")
    name, digest = CHANGE_MANAGER_IMAGE.split("@sha256:")
    body = json.loads(sent.body)
    # Its proxy labels are `test_change_manager_labels.py`'s.
    assert body.pop("custom_labels")
    assert body.pop("is_container_label_readonly_enabled") is False
    assert (
        body
        == PLACED
        | {
            "docker_registry_image_name": name,
            "docker_registry_image_tag": digest,
            "ports_exposes": "8000",
            "custom_docker_run_options": "--add-host id.example.test:10.240.251.254",
            "instant_deploy": True,
        }
        | SERVED
    )


def test_a_token_not_placed_creates_nothing_and_sends_nothing():
    sender = FakeSender()
    with pytest.raises(VendorFailed):
        coolify(sender, token=None).create_database(NEW, POSTGRES_IMAGE)
    assert sender.sent == []


@pytest.mark.parametrize(
    ("find", "key"), [("app_named", "applications"), ("database_named", "postgresqls")]
)
def test_a_resource_is_found_by_its_name_in_the_clients_project_and_environment(find, key):
    listed = [{"uuid": "otheruuid1", "name": "another"}, {"uuid": "madeapp1", "name": "a-new-app"}]
    sender = FakeSender(json_reply(200, {"name": "production", key: listed}))
    assert getattr(coolify(sender), find)("projecta", "production", "a-new-app") == "madeapp1"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("GET", f"https://{HOST}/api/v1/projects/projecta/production")


@pytest.mark.parametrize("find", ["app_named", "database_named"])
def test_a_name_coolify_doesnt_hold_there_is_none(find):
    listed = {"applications": [{"uuid": "otheruuid1", "name": "another"}], "postgresqls": []}
    sender = FakeSender(json_reply(200, listed))
    assert getattr(coolify(sender), find)("projecta", "production", "a-new-app") is None


TWICE = [{"uuid": "madeapp1", "name": "a-new-app"}, {"uuid": "madeapp2", "name": "a-new-app"}]


@pytest.mark.parametrize(
    "listed",
    [
        {"applications": TWICE},
        {"applications": [{"uuid": "Not A Uuid", "name": "a-new-app"}]},
        {"applications": [{"name": "a-new-app"}]},
        {"applications": ["a-new-app"]},
        {"name": "production"},
        [{"uuid": "madeapp1", "name": "a-new-app"}],
    ],
)
def test_a_list_not_of_coolifys_contract_finds_nothing(listed):
    with pytest.raises(VendorFailed):
        coolify(FakeSender(json_reply(200, listed))).app_named(
            "projecta", "production", "a-new-app"
        )


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_a_create_coolify_refuses_outright_made_nothing(status):
    sender = FakeSender(json_reply(status, {"message": "made-up"}))
    with pytest.raises(NothingMade):
        coolify(sender).create_database(NEW, POSTGRES_IMAGE)


@pytest.mark.parametrize("status", [200, 409, 500, 502])
def test_a_create_coolify_answers_otherwise_may_have_made_it(status):
    sender = FakeSender(json_reply(status, {"message": "made-up"}))
    with pytest.raises(VendorFailed) as failed:
        coolify(sender).create_app(NEW, "githubappone", "owner/a-web", "main", 3000, DOMAINS, HOSTS)
    assert not isinstance(failed.value, NothingMade)
