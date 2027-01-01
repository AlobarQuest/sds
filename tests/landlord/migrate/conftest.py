"""A landlord that runs migrations, served as `tests.landlord.conftest` serves one, with a fake
Docker that builds and runs, a fake hosting that gives each app's source and settings, and a list
that gives each client its hosting and a database. Nothing here is real: each setting's value is
made when the tests run, and holds `VALUE_MARK`, so a test can show a value never reaches a log
line, a reply, or the build."""

import io
import json
import secrets
import tarfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from sds.identity_and_secrets.landlord_migrate import (
    APP_KEY,
    ASK_ID_KEY,
    COMMAND_KEY,
    COMMIT_KEY,
    MIGRATE_PATH,
)
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.landlord.created import DATABASE, created_record
from sds.landlord.settings import MigrationSettings
from sds.landlord.vendors import AppBranch, AppSettings, AppSource, VendorFailed
from tests.fakes.docker.conftest import FakeDocker
from tests.landlord.conftest import (
    COMMIT,
    FakeCode,
    FakeHosting,
    FakeTokens,
    fake_launches,
    running_landlord,
)
from tests.landlord.creates.conftest import hosting_table

ASK_ID = "0b6f2c1e-made-up-migration"
REFUSAL = {"refused": "not_on_the_list"}
VALUE_MARK = "zz-setting-q7"
LIMITS = MigrationSettings(cpu_millicores=1000, memory_mib=1024, seconds=300)
DOCKERFILE = b"FROM registry.example.test/made-up/node@sha256:" + b"ab" * 32 + b"\n"
APP_FILES = {
    "web/Dockerfile": ("100644", DOCKERFILE),
    "web/app.json": ("100644", b'{"made-up": true}\n'),
    "web/migrations/0001.sql": ("100644", b"create table made_up (id int);\n"),
    "README.md": ("100644", b"made-up readme outside the app's folder\n"),
}
SOURCES = {
    "appuuida1": AppSource(AppBranch("made-up-owner/a-web", "main"), "web", "Dockerfile"),
    "appuuidb1": AppSource(AppBranch("made-up-owner/b-web", "main"), "", "Dockerfile"),
}


def address(host: str, scheme: str = "postgres", rest: str = ":5432/app") -> str:
    """A database's address at `host`, its password made when the test runs."""
    return f"{scheme}://app_role:{secrets.token_hex(8)}-{VALUE_MARK}@{host}{rest}"


def made_up_settings() -> AppSettings:
    """An app's own settings, its database role's among them, each value made when the test runs."""
    return AppSettings({"DATABASE_URL": address("dbuuida1"), "THEME": f"dark-{VALUE_MARK}"})


@dataclass
class MigratingHosting(FakeHosting):
    """The hosting, which gives each app's source and settings, and records each app asked."""

    sources: dict[str, AppSource] = field(default_factory=lambda: dict(SOURCES))
    settings: dict[str, AppSettings] = field(default_factory=dict)
    asked_settings: list[str] = field(default_factory=list)
    settings_failing: bool = False
    # The host the hosting reports for a database, by its uuid: the uuid itself unless given here.
    database_hosts: dict[str, str] = field(default_factory=dict)
    host_failing: bool = False

    def app_source(self, app: str) -> AppSource:
        if self.failing:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.sources[app]

    def app_settings(self, app: str) -> AppSettings:
        self.asked_settings.append(app)
        if self.settings_failing:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.settings.setdefault(app, made_up_settings())

    def database_host(self, database: str) -> str:
        if self.host_failing:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.database_hosts.get(database, database)


class MigratingDocker(FakeDocker):
    """`FakeDocker`, which prints a line for each removal, so a test can read the landlord's log
    line before it."""

    def remove_image(self, image, *, used=True):
        print(json.dumps({"event": "fake remove", "name": image}), flush=True)
        super().remove_image(image, used=used)

    def remove_container(self, name):
        print(json.dumps({"event": "fake remove", "name": name}), flush=True)
        super().remove_container(name)

    def remove_network(self, name):
        print(json.dumps({"event": "fake remove a network", "name": name}), flush=True)
        super().remove_network(name)

    @property
    def removed_for_the_run(self) -> list[str]:
        """Each container and image removed but the firewall's probes."""
        return [each for each in self.removed if not each.startswith(("probe-", "control-"))]


@dataclass
class Migrating:
    """The running landlord, and what its migrations use."""

    running: Any
    hosting: MigratingHosting
    code: FakeCode

    def ask(self, body, *, client="client-a"):
        status, reply = self.running.ask(MIGRATE_PATH, body, client=client)
        return status, (json.loads(reply) if reply else None)

    @property
    def docker(self) -> MigratingDocker:
        return self.running.launches.docker

    @property
    def journal(self):
        return self.running.launches.journal


def migrating_landlord(tmp_path, migrations: MigrationSettings | None = LIMITS):
    """The fixture's landlord, with `migrations` as its limits."""
    hosting = MigratingHosting()
    code = FakeCode(files=dict(APP_FILES))
    launches = fake_launches(tmp_path, docker=MigratingDocker(tmp_path / "docker"), code=code)
    return (
        running_landlord(tmp_path, FakeTokens(), hosting, launches=launches, migrations=migrations),
        hosting,
        code,
    )


@pytest.fixture
def migrating(tmp_path):
    served, hosting, code = migrating_landlord(tmp_path)
    with served as running:
        clients = Path(str(running.paths["clients"]))
        clients.write_text(
            clients.read_text() + hosting_table("client-a", "a") + hosting_table("client-b", "b")
        )
        journal = running.launches.journal
        journal.write_created("a-database", created_record("client-a", DATABASE, "dbuuida1", 1, 1))
        journal.write_created("b-database", created_record("client-b", DATABASE, "dbuuidb1", 1, 1))
        yield Migrating(running, hosting, code)


def migrate_body(**changed: Any) -> dict[str, Any]:
    """client-a's ask to run its app's migrations on its database, with `changed` in place of its
    values."""
    return {
        APP_KEY: "a-web-app",
        RESOURCE: "a-database",
        COMMAND_KEY: "migrate",
        COMMIT_KEY: COMMIT,
        ASK_ID_KEY: ASK_ID,
    } | changed


def done(exit_code=0, ask_id=ASK_ID):
    return {RESOURCE: "a-database", ASK_ID_KEY: ask_id, EXIT_CODE: exit_code}


EXIT_CODE = "exit_code"


def files_in(context: bytes) -> dict[str, bytes]:
    """Each regular file in a build's context, by its path."""
    with tarfile.open(fileobj=io.BytesIO(context)) as tar:
        return {
            member.name: (tar.extractfile(member) or io.BytesIO()).read()
            for member in tar.getmembers()
            if member.isfile()
        }
