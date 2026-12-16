"""A landlord that creates, served as `tests.landlord.conftest` serves one, with a fake hosting
that creates and a list that gives each client its hosting. Nothing here is real."""

from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_create_change_manager import CREATE_CHANGE_MANAGER_PATH
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH
from sds.landlord.vendors import NewResource, VendorFailed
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


HOSTED_LIST = LIST + hosting_table("client-a", "a") + hosting_table("client-b", "b")


@dataclass
class Created:
    kind: str
    new: NewResource
    given: tuple[object, ...]
    uuid: str


@dataclass
class CreatingHosting(FakeHosting):
    """The fake hosting, which also creates: each create gives a new uuid, or raises
    `VendorFailed` while `failing_creates`."""

    created: list[Created] = field(default_factory=list)
    failing_creates: bool = False

    def _create(self, kind: str, new: NewResource, *given: object) -> str:
        if self.failing_creates:
            raise VendorFailed("Coolify answered 500, not 201")
        uuid = f"made{kind.replace('-', '')}{len(self.created) + 1}"
        self.created.append(Created(kind, new, given, uuid))
        return uuid

    def create_app(
        self, new: NewResource, github_app: str, repository: str, branch: str, port: int
    ) -> str:
        return self._create("app", new, github_app, repository, branch, port)

    def create_database(self, new: NewResource, image: str) -> str:
        return self._create("database", new, image)

    def create_image_app(self, new: NewResource, image: str, port: int) -> str:
        return self._create("image-app", new, image, port)


@pytest.fixture
def creating(tmp_path):
    with running_landlord(tmp_path, FakeTokens(), CreatingHosting()) as running:
        (tmp_path / "clients.toml").write_text(HOSTED_LIST)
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
    } | changed


ASKS = {
    "app": (CREATE_APP_PATH, app_body),
    "database": (CREATE_DATABASE_PATH, database_body),
    "change manager": (CREATE_CHANGE_MANAGER_PATH, change_manager_body),
}
