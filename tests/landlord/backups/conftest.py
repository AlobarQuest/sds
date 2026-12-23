"""A landlord that backs up databases, served as `tests.landlord.conftest` serves one, with a fake
Docker whose `sh` runs a fake `pg_dump`, a fake bucket store, a buckets file, and a placed R2
credential for each of two clients, each with a database created for it. Nothing here is real:
each credential is made when the tests run."""

import json
import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest

from sds.identity_and_secrets.landlord_backup import ASK_ID_KEY
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.backup_settings import Backups, BackupSettings
from sds.landlord.created import DATABASE, created_record
from sds.landlord.state_copy import StateCopies
from sds.landlord.state_files import StateFiles
from sds.landlord.vendors import VendorFailed
from tests.fakes.docker.conftest import FakeDocker
from tests.landlord.conftest import FakeHosting, FakeTokens, fake_launches, running_landlord

ASK_ID = "0b6f2c1e-made-up-backup"
REFUSAL = {"refused": "not_on_the_list"}
# The most bytes a dump may be in these tests.
MOST_BYTES = 64
RETENTION_DAYS = 14


def made_up_dump() -> bytes:
    """A dump's bytes, made when the test runs, which no file holds."""
    return b"PGDMP-made-up-" + secrets.token_hex(8).encode()


def made_up_r2_credential() -> tuple[str, str]:
    return secrets.token_hex(16), secrets.token_hex(32)


@dataclass
class FakeStorage:
    """Each client's bucket: each key's body, by the bucket's name. It records each call with the
    credential's key id it was given, and prints a line for each delete, so a test can read the
    landlord's log line before it. Each call in `failing` raises `VendorFailed`."""

    buckets: dict[str, dict[str, bytes]] = field(default_factory=dict)
    calls: list[tuple[str, str, str, str]] = field(default_factory=list)
    secrets_seen: list[str] = field(default_factory=list)
    failing: set[str] = field(default_factory=set)

    def _called(self, what, bucket, credential, key):
        self.calls.append((what, bucket, credential.key_id, key))
        self.secrets_seen.append(credential.secret.reveal())
        if what in self.failing:
            raise VendorFailed(f"R2 answered 500 to {what.upper()}, not 200")

    def put(self, bucket, credential, key, body):
        self._called("put", bucket, credential, key)
        whole = b"".join(body.pieces()) if isinstance(body, FileBody) else body
        self.buckets.setdefault(bucket, {})[key] = whole

    def _object(self, bucket, key):
        try:
            return self.buckets[bucket][key]
        except KeyError:
            raise VendorFailed("R2 answered 404 to GET, not 200") from None

    def get(self, bucket, credential, key, most):
        self._called("get", bucket, credential, key)
        body = self._object(bucket, key)
        assert len(body) <= most
        return body

    def get_into(self, bucket, credential, key, size, into):
        self._called("get_into", bucket, credential, key)
        into.write(self._object(bucket, key)[:size])

    def keys(self, bucket, credential, prefix):
        self._called("keys", bucket, credential, prefix)
        return sorted(key for key in self.buckets.get(bucket, {}) if key.startswith(prefix))

    def delete(self, bucket, credential, key):
        self._called("delete", bucket, credential, key)
        print(json.dumps({"event": "fake delete", "key": key}), flush=True)
        self.buckets.get(bucket, {}).pop(key, None)


@dataclass
class Backing:
    """The running landlord, and what its backups use."""

    running: Any
    storage: FakeStorage
    dumps: Any
    credentials: dict[str, tuple[str, str]]
    dump: bytes
    backups: Backups

    def ask(self, body, *, client="client-a"):
        return self.running.ask("/v1/backup", body, client=client)

    @property
    def docker(self):
        return self.running.launches.docker

    @property
    def dumped(self):
        """Each container a dump was run in."""
        return [name for name, _ in self.docker.executed]


def place(path, value):
    path.write_text(value)
    path.chmod(0o400)


@contextmanager
def backing_landlord(tmp_path, storage=None, most_bytes=MOST_BYTES):
    """A landlord that backs up into `storage`, a fake bucket store unless given, each dump up to
    `most_bytes`."""
    credentials = {client: made_up_r2_credential() for client in ("client-a", "client-b")}
    buckets = tmp_path / "buckets.toml"
    tables = []
    for client, (key_id, secret) in credentials.items():
        placed = tmp_path / f"r2-{client}"
        place(placed, f"{key_id}:{secret}")
        tables.append(f'[clients.{client}]\nbucket = "sds-{client}"\ncredential = "{placed}"\n')
    buckets.write_text("\n".join(tables))
    storage = storage or FakeStorage()
    docker = FakeDocker(tmp_path / "docker")
    dump = made_up_dump()
    docker.programs["sh"] = lambda root, arguments: (0, dump)
    launches = fake_launches(tmp_path, docker=docker)
    backups = Backups(
        storage=storage,
        settings=BackupSettings(buckets, most_bytes, 60, RETENTION_DAYS),
        dumps=tmp_path / "state" / "dumps",
    )
    files = StateFiles(
        state=tmp_path / "state",
        clients=tmp_path / "clients.toml",
        hashes=tmp_path / "hashes.json",
        buckets=buckets,
        dumps=backups.dumps,
        secrets=frozenset({tmp_path / "state" / "created" / "coolify-token.json"}),
    )
    with running_landlord(
        tmp_path,
        FakeTokens(),
        FakeHosting(),
        launches=launches,
        backups=backups,
        state_copies=StateCopies(files, backups, launches),
    ) as running:
        journal = running.launches.journal
        journal.write_created("a-database", created_record("client-a", DATABASE, "dbuuida1", 1, 1))
        journal.write_created("b-database", created_record("client-b", DATABASE, "dbuuidb1", 1, 1))
        yield Backing(running, storage, backups.dumps, credentials, dump, backups)


@pytest.fixture
def backing(tmp_path):
    with backing_landlord(tmp_path) as made:
        yield made


def backup_body(**changed: Any) -> dict[str, Any]:
    """client-a's ask to back up its database, with `changed` in place of its values."""
    return {RESOURCE: "a-database", ASK_ID_KEY: ASK_ID} | changed
