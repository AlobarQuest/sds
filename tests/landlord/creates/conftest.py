"""A landlord that creates, served as `tests.landlord.conftest` serves one, with a fake hosting
that creates and a list that gives each client its hosting. Nothing here is real."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from ipaddress import IPv4Address

import pytest

from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_create_change_manager import CREATE_CHANGE_MANAGER_PATH
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH
from sds.landlord.vendors import AppBranch, HostEntry, NewResource, NothingMade, VendorFailed
from tests.fakes.docker.conftest import FakeDocker
from tests.landlord.conftest import LIST, FakeHosting, FakeTokens, running_landlord

CHANGE_MANAGER_IMAGE = "registry.example.test/made-up/change-manager@sha256:" + "ef" * 32
POSTGRES_IMAGE = "registry.example.test/made-up/postgres@sha256:" + "12" * 32


def hosting_table(client: str, letter: str) -> str:
    return f"""
[clients.{client}.hosting]
project = "project{letter}"
environment = "production"
server = "serverone"
github_app = "githubappone"
apps_network = "{client}-apps"
apps_destination = "destination{letter}1"
instance_network = "{client}-instance"
instance_destination = "destination{letter}2"
change_manager_image = "{CHANGE_MANAGER_IMAGE}"
database_image = "{POSTGRES_IMAGE}"
"""


# Each client's networks' subnets, and the proxy's fixed address on three of them.
SUBNETS = {
    "client-a-apps": "10.240.250.0/24",
    "client-a-instance": "10.240.251.0/24",
    "client-b-apps": "10.240.252.0/24",
    "client-b-instance": "10.240.253.0/24",
}
APPS_PROXY = IPv4Address("10.240.250.254")
INSTANCE_PROXY = IPv4Address("10.240.251.254")
B_APPS_PROXY = IPv4Address("10.240.252.254")
HOSTED_LIST = LIST + hosting_table("client-a", "a") + hosting_table("client-b", "b")


@dataclass
class Created:
    kind: str
    new: NewResource
    given: tuple[object, ...]
    uuid: str


@dataclass
class CreatingHosting(FakeHosting):
    """The fake hosting, which also creates: each create gives a new uuid. While
    `failing_creates` it makes nothing and raises `VendorFailed`; while `refusing_creates` it makes
    nothing and raises `NothingMade`; while `losing_replies` it makes the resource and then raises
    `VendorFailed`, as a reply lost on the way would. It finds what it made by name, or raises
    `VendorFailed` while `failing_lookups`."""

    created: list[Created] = field(default_factory=list)
    failing_creates: bool = False
    refusing_creates: bool = False
    losing_replies: bool = False
    failing_lookups: bool = False
    push_deploys: bool | None = False
    """Whether a push deploys each app, or None while the hosting doesn't say."""

    def deploys_on_a_push(self, app: str) -> bool:
        if self.push_deploys is None:
            raise VendorFailed("Coolify's reply doesn't say whether a push deploys the application")
        return self.push_deploys

    def _create(self, kind: str, new: NewResource, *given: object) -> str:
        if self.failing_creates:
            raise VendorFailed("Coolify answered 500, not 201")
        if self.refusing_creates:
            raise NothingMade("Coolify answered 422, not 201")
        uuid = f"made{kind.replace('-', '')}{len(self.created) + 1}"
        self.created.append(Created(kind, new, given, uuid))
        if kind == "app":
            # An app's create gives its GitHub App, repository, branch, port, domains, and hosts.
            self.branches[uuid] = AppBranch(str(given[1]), str(given[2]))
        if self.losing_replies:
            raise VendorFailed("Coolify gave no answer: NoAnswer")
        return uuid

    def _named(self, kinds: set[str], project: str, environment: str, name: str) -> str | None:
        if self.failing_lookups:
            raise VendorFailed("Coolify answered 500, not 200")
        found = [
            each.uuid
            for each in self.created
            if each.kind in kinds
            and (each.new.project, each.new.environment, each.new.name)
            == (project, environment, name)
        ]
        return found[0] if found else None

    def app_named(self, project: str, environment: str, name: str) -> str | None:
        return self._named({"app", "image-app"}, project, environment, name)

    def database_named(self, project: str, environment: str, name: str) -> str | None:
        return self._named({"database"}, project, environment, name)

    def create_app(
        self,
        new: NewResource,
        github_app: str,
        repository: str,
        branch: str,
        port: int,
        domains: Sequence[str],
        hosts: Sequence[HostEntry],
    ) -> str:
        return self._create(
            "app", new, github_app, repository, branch, port, tuple(domains), tuple(hosts)
        )

    def create_database(self, new: NewResource, image: str) -> str:
        return self._create("database", new, image)

    def create_image_app(
        self,
        new: NewResource,
        image: str,
        port: int,
        domains: Sequence[str],
        hosts: Sequence[HostEntry],
    ) -> str:
        return self._create("image-app", new, image, port, tuple(domains), tuple(hosts))


@pytest.fixture
def creating(tmp_path):
    with running_landlord(tmp_path, FakeTokens(), CreatingHosting()) as running:
        (tmp_path / "clients.toml").write_text(HOSTED_LIST)
        docker = running.launches.docker
        assert isinstance(docker, FakeDocker)
        docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
        yield running


def app_body(**changed: object) -> dict[str, object]:
    """client-a's ask to create a member's app, with `changed` in place of its values."""
    return {
        "resource": "a-new-app",
        "repository": "a-web",
        "branch": "main",
        "network": "client-a-apps",
        "port": 3000,
        "cpu_millicores": 500,
        "memory_mib": 256,
        "domains": ["web-a.example.test"],
    } | changed


def database_body(**changed: object) -> dict[str, object]:
    return {
        "resource": "a-new-database",
        "network": "client-a-apps",
        "cpu_millicores": 500,
        "memory_mib": 512,
    } | changed


def change_manager_body(**changed: object) -> dict[str, object]:
    return {
        "resource": "a-change-manager",
        "network": "client-a-instance",
        "port": 8000,
        "cpu_millicores": 500,
        "memory_mib": 256,
        "domains": ["change-manager-a.example.test"],
    } | changed


ASKS = {
    "app": (CREATE_APP_PATH, app_body),
    "database": (CREATE_DATABASE_PATH, database_body),
    "change manager": (CREATE_CHANGE_MANAGER_PATH, change_manager_body),
}
