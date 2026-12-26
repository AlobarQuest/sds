"""An existing app and its database, as the takeover's command meets them: a fake Coolify under the
real adapter, a fake Docker whose containers' commands run here against the tests' real PostgreSQL,
as `tests.landlord.restore.conftest` runs them, and a fake bucket store. Nothing here is real."""

import json
import os
import shutil
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from sqlalchemy import text

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.coolify import Coolify
from sds.landlord.coolify_labels import APP_LABEL, DATABASE_LABEL, PREVIEW_LABEL
from sds.landlord.coolify_version import CoolifysVersion
from sds.landlord.launches import LABEL
from sds.landlord.take_over import take_over
from sds.landlord.take_over_refusals import Asked
from sds.landlord.vendors import Container, VendorFailed
from tests.landlord.backups.conftest import FakeStorage, backing_landlord
from tests.landlord.conftest import Placed, Sent, json_reply, outbound
from tests.landlord.restore.conftest import MOST_BYTES, TOOLS, LocalPostgres
from tests.record.conftest import Server, read_test_address

HOST = "coolify.example.test"
APP = "newappuuid1"
DATABASE = "newdbuuid1"
APPS = f"/api/v1/applications/{APP}"
DATABASES = f"/api/v1/databases/{DATABASE}"
IMAGE = "postgres@sha256:" + "ef" * 32
# Each stands in a place whose content the command must never show.
SECRET = "zz-made-up-setting-value"
CONTENT = "zz-made-up-row-content"
TABLES = {"public.people": 3, 'public."Odd ""name"""': 1, "shop.orders": 2, "shop.empty": 0}
FILL = f"""
CREATE TABLE public.people (id text PRIMARY KEY, at timestamptz DEFAULT now());
INSERT INTO public.people (id) VALUES ('{CONTENT}'), ('two'), ('three');
CREATE TABLE public."Odd ""name\"\"" (one int);
INSERT INTO public."Odd ""name\"\"" VALUES (1);
CREATE SCHEMA shop;
CREATE TABLE shop.orders (n int);
INSERT INTO shop.orders VALUES (1), (2);
CREATE TABLE shop.empty (n int);
"""


@dataclass
class FakeCoolify:
    """Coolify's replies by path, each a status and a body; and each request it was sent."""

    replies: dict[str, Any]
    sent: list[Sent] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append(Sent(method, url, dict(headers), body or b""))
        path = urlsplit(url).path
        if path == "/api/v1/version":
            return Reply(200, b"4.7.13")
        given = self.replies.get(path)
        return json_reply(404, {"message": SECRET}) if given is None else json_reply(200, given)


def coolifys_replies() -> dict[str, Any]:
    return {
        APPS: {
            "uuid": APP,
            "name": "Made-up shop",
            "build_pack": "dockerfile",
            "git_repository": "made-up-owner/shop",
            "git_branch": "main",
            "fqdn": "https://www.shop.example.test,https://shop.example.test",
        },
        f"{APPS}/envs": [
            {"key": "DATABASE_URL", "value": f"postgres://u:{SECRET}@{DATABASE}:5432/shop"},
            {"key": "CACHE_URL", "value": f"redis://:{SECRET}@cache.example.test:6379/0"},
            {"key": "API_KEY", "value": SECRET},
            {"key": "BUILD_ONLY", "value": SECRET, "is_runtime": False},
            {"key": "API_KEY", "value": SECRET, "is_preview": True},
        ],
        f"{APPS}/storages": {
            "persistent_storages": [
                {"name": "shop-uploads", "mount_path": "/app/uploads", "host_path": None}
            ],
            "file_storages": [
                {
                    "fs_path": "/data/coolify/shop.conf",
                    "mount_path": "/app/shop.conf",
                    "is_directory": False,
                    "content": SECRET,
                }
            ],
        },
        f"{APPS}/destinations": [{"network": "coolify", "server_uuid": "serveruuid1"}],
        DATABASES: {
            "uuid": DATABASE,
            "database_type": "standalone-postgresql",
            "internal_db_url": f"postgres://u:{SECRET}@{DATABASE}:5432/shop",
        },
    }


class TakingDocker(LocalPostgres):
    """The server's containers, by name, and what the command does to them, in `did`. The source is
    the test's own database; a throwaway container is a new one on the same server, which goes when
    the container does. `after_restore` is run on the copy once it's restored."""

    def __init__(self, url, server, source):
        super().__init__(url)
        self.server = server
        self.source = source
        self.standing = {
            f"{APP}-20261215T200000": Container(
                "", {APP_LABEL: APP, PREVIEW_LABEL: "0"}, ("coolify", "by-hand"), True
            ),
            DATABASE: Container("", {DATABASE_LABEL: DATABASE}, ("coolify",), True),
        }
        self.proofs: dict[str, Any] = {}
        self.did: list[tuple[str, str]] = []
        self.others = ["postgres"]
        self.not_ready = 0
        self.failing: set[str] = set()
        self.after_restore = lambda copy: None

    def _fail(self, what):
        if what in self.failing:
            raise VendorFailed(f"Docker answered 500 to {what}")

    def containers(self, label):
        key, _, value = label.partition("=")
        labels = {name: each.labels for name, each in self.proofs.items()}
        proofs = [Container(name, given, ("none",), True) for name, given in labels.items()]
        named = [replace(each, name=name) for name, each in self.standing.items()] + proofs
        return [e for e in named if key in e.labels and value in ("", e.labels[key])]

    def pinned_image(self, name):
        self._fail("pinned_image")
        assert name in self.standing
        return IMAGE

    def create_proof(self, name, new):
        self.did.append(("create", name))
        self._fail("create_proof")
        self.proofs[name] = new

    def start(self, name):
        self.did.append(("start", name))
        self._fail("start")

    def remove_container(self, name):
        self.did.append(("remove", name))
        self._fail("remove_container")
        self.proofs.pop(name, None)
        self.server.run(f'DROP DATABASE IF EXISTS "{copy_in(name)}" WITH (FORCE)')

    def _run(self, name, command, given=b""):
        assert name == DATABASE or name in self.proofs
        self.before(command)
        self.executed.append(tuple(command))
        self.ran_in.append(name)
        told = " ".join(command)
        if "pg_isready" in told:
            self.not_ready -= 1
            return (0 if self.not_ready < 0 else 2), b"", b""
        if "datistemplate" in told:
            # The tests' server holds other tests' databases too.
            return 0, json.dumps(self.others).encode(), b""
        self.settings["POSTGRES_DB"] = self.source if name == DATABASE else "postgres"
        ran = self._local(command, given)
        if "pg_restore" in told:
            self.after_restore(copy_in(name))
        return ran


def copy_in(container):
    """The name of the database a proof restores into."""
    return container.replace("-", "_")


@dataclass
class Taking:
    """The landlord and what stands on its server, with the takeover's command to run on it."""

    landlord: Any
    server: Server
    source: Any
    docker: TakingDocker
    coolify: FakeCoolify
    storage: FakeStorage
    state: Path

    def run(self, app=APP, databases=(DATABASE,), client="client-a", kept_free_mib=1):
        asked = Asked(client, app, tuple(databases))
        return take_over(self.landlord, self.docker, self.state, kept_free_mib, asked)

    def refused(self, **given):
        """The reason of a run that was refused, with nothing backed up, made, or kept."""
        result = self.run(**given)
        assert result.answer is Answer.FAILED
        assert result.reason.startswith("refused, and nothing is backed up")
        assert (self.objects, self.docker.did, self.docker.executed) == ({}, [], [])
        assert not (self.state / "take-overs").exists()
        return result.reason

    def kept(self):
        return json.loads((self.state / "take-overs" / f"client-a.{APP}.json").read_text())

    def on(self, database, statement):
        """Runs `statement` in the database named so."""
        found = self.source.__class__(self.server, database)
        with found.engine().begin() as connection:
            result = connection.execute(text(statement))
            rows = result.all() if result.returns_rows else []
        found.close()
        return rows

    @property
    def objects(self):
        return self.storage.buckets.get("sds-client-a", {})


@pytest.fixture
def taking(tmp_path):
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    if missing:
        pytest.skip(f"couldn't check: {', '.join(missing)} isn't on this machine")
    server = Server(read_test_address(os.environ))
    docker = None
    try:
        server.make_roles()
        source = server.make_database()
        with source.engine().begin() as connection:
            connection.execute(text(FILL))
            connection.execute(text(f"ALTER TABLE shop.orders OWNER TO {server.owner}"))
            connection.execute(text(f"GRANT SELECT ON public.people TO {server.running}"))
        # A write to the source is refused from here on.
        server.run(f"ALTER DATABASE {source.name} SET default_transaction_read_only = on")
        docker, storage = TakingDocker(server.url, server, source.name), FakeStorage()
        coolify = FakeCoolify(coolifys_replies())
        hosting = Coolify(HOST, Placed("made-up-coolify-token"), outbound(coolify))
        with backing_landlord(tmp_path, storage, MOST_BYTES) as backing:
            served = replace(
                backing.running.served,
                hosting=hosting,
                launches=replace(backing.running.launches, docker=docker),
                coolifys_version=CoolifysVersion(hosting.version),
            )
            yield Taking(served, server, source, docker, coolify, storage, tmp_path / "state")
        source.close()
    finally:
        for name in list(docker.proofs) if docker is not None else ():
            server.run(f'DROP DATABASE IF EXISTS "{copy_in(name)}" WITH (FORCE)')
        server.drop_everything()


def proof_labels(expires="2026-12-15T23:00:00+00:00"):
    return {LABEL: "proof", "sds.landlord.expires-at": expires}
