"""One landlord that holds two made-up clients, each with everything an ask can name: a repository,
an app and its container, a database, a record, a bucket, its hosting, and a launch. Everything but
the landlord's own code is one of the fakes its other tests use."""

import copy
import json
from dataclasses import dataclass
from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.backup_settings import Backups, BackupSettings
from sds.landlord.created import DATABASE, created_record
from sds.landlord.journal import LOCK_SUFFIX
from sds.landlord.vendors import AppSettings, AppSource, NewContainer
from tests.landlord.backups.conftest import (
    MOST_BYTES,
    RETENTION_DAYS,
    FakeStorage,
    made_up_dump,
    made_up_r2_credential,
    place,
)
from tests.landlord.conftest import (
    BRANCHES,
    PINNED_IMAGE,
    FakeCode,
    FakeTokens,
    fake_launches,
    made_up_credential,
    record_table,
    running_landlord,
    start_body,
    write_hashes,
)
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS, CreatingHosting
from tests.landlord.migrate.conftest import (
    APP_FILES,
    LIMITS,
    MigratingDocker,
    MigratingHosting,
    address,
)

FIRST, SECOND = "testclient", "secondclient"
# The other tests' two clients, and the letter each one's names have there.
WERE = {"client-a": FIRST, "client-b": SECOND}


def named(text: str) -> str:
    """`text` with this folder's two clients in place of the other tests'."""
    for was, name in WERE.items():
        text = text.replace(was, name)
    return text


@dataclass
class EveryHosting(CreatingHosting, MigratingHosting):
    """The hosting, with all that any ask needs of it."""


@dataclass
class Both:
    """The running landlord, and what its vendors were asked for."""

    running: Any
    storage: FakeStorage
    folder: Any

    def ask(self, path, body, client):
        return self.running.ask(path, body, client=client)

    def start(self, client, repository):
        """A launch of `client`'s, by its name."""
        body = start_body(repository=repository)
        status, reply = self.ask(START_PATH, body, client)
        assert status == 200, reply
        return json.loads(reply)["launch"]

    def done(self):
        """All that any ask has changed or read: at each vendor, and in the landlord's own state."""
        hosting, docker = self.running.hosting, self.running.launches.docker
        # An empty lock holds nothing.
        files = (path for path in self.folder.rglob("*") if path.is_file())
        kept = sorted(path for path in files if path.suffix != LOCK_SUFFIX or path.stat().st_size)
        return copy.deepcopy(
            {
                "tokens": self.running.tokens.asked,
                "code": self.running.launches.code.asked,
                "deployed": hosting.deployed,
                "variables": hosting.variables,
                "restarted": hosting.restarted,
                "logs": hosting.logs_read,
                "settings": hosting.asked_settings,
                "created": hosting.created,
                "storage": self.storage.calls,
                "containers": [(n, each.networks) for n, each in docker.containers_.items()],
                "networks": docker.networks_,
                "executed": docker.executed,
                "put": docker.put,
                "builds": docker.builds,
                "removed": docker.removed,
                "state": {str(path): path.read_bytes() for path in kept},
            }
        )


def _buckets(folder):
    """The landlord's buckets file, giving each client a bucket and a credential of its own."""
    tables = []
    for client in WERE.values():
        placed = folder / f"r2-{client}"
        place(placed, ":".join(made_up_r2_credential()))
        tables.append(f'[clients.{client}]\nbucket = "sds-{client}"\ncredential = "{placed}"\n')
    (folder / "buckets.toml").write_text("\n".join(tables))
    return folder / "buckets.toml"


@pytest.fixture
def both(tmp_path):
    credentials = {client: made_up_credential() for client in WERE.values()}
    records = record_table("client-a") + record_table("client-b")
    (tmp_path / "clients.toml").write_text(named(HOSTED_LIST + records))
    write_hashes(tmp_path / "hashes.json", credentials)

    docker = MigratingDocker(tmp_path / "docker")
    dump = made_up_dump()
    docker.programs |= {
        "sh": lambda root, given: (0, dump),
        "made-up": lambda root, given: (0, b""),
    }
    docker.networks_ |= {named(name): (subnet, {}) for name, subnet in SUBNETS.items()}
    code = FakeCode(files=dict(APP_FILES))
    launches = fake_launches(tmp_path, docker=docker, code=code)
    storage, hosting = FakeStorage(), EveryHosting()
    settings = BackupSettings(_buckets(tmp_path), MOST_BYTES, 60, RETENTION_DAYS)
    with running_landlord(
        tmp_path,
        FakeTokens(),
        hosting,
        launches=launches,
        backups=Backups(storage, settings, tmp_path / "state" / "dumps"),
        migrations=LIMITS,
        credentials=credentials,
    ) as running:
        for client, letter in ((FIRST, "a"), (SECOND, "b")):
            record = created_record(client, DATABASE, f"dbuuid{letter}1", 1, 1)
            launches.journal.write_created(f"{letter}-database", record)
            app = NewContainer(PINNED_IMAGE, ("app",), {}, f"{client}-apps", 1, 1, "/")
            docker.create_container(f"appuuid{letter}1-123456789012", app)
            database = {"DATABASE_URL": address(f"dbuuid{letter}1")}
            hosting.settings[f"appuuid{letter}1"] = AppSettings(database)
            source = AppSource(BRANCHES[f"appuuid{letter}1"], "web", "Dockerfile")
            hosting.sources[f"appuuid{letter}1"] = source
        yield Both(running, storage, tmp_path / "state")
