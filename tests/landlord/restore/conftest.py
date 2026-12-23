"""A client's record in real PostgreSQL, backed up and restored through the landlord's own commands.

`LocalPostgres` stands where Docker does: it runs each command the landlord would run in the
database's container on this machine, with the settings a container has, against the tests' server.
The bucket store is a fake. Without PostgreSQL's own client tools here, each test is skipped, which
`make check` answers as couldn't check, never as passed."""

import os
import shutil
import subprocess
import types
from dataclasses import dataclass, replace
from typing import Any

import pytest

from sds.landlord.backups import back_up
from sds.landlord.docker import ERRORS_CAP
from sds.landlord.dumps import Source
from sds.landlord.restore import Asked, restore
from sds.landlord.vendors import Executed, PastCap
from sds.record.member_entries import MemberName
from sds.record.samples import about_member, every_kind
from tests.landlord.backups.conftest import FakeStorage, backing_landlord
from tests.record.conftest import Server, read_test_address

TOOLS = ("sh", "timeout", "psql", "pg_dump", "pg_restore")
CONTAINER = "recorduuida1"
RESOURCE = "client-a-record"
ASK = "made-up-record-backup"
WORKS = ("made-up-work-1", "made-up-work-2")
MEMBER = MemberName(client="client-a", name="member-1")
MOST_BYTES = 16 * 1024 * 1024


class LocalPostgres:
    """Runs a container's commands here. Each command is recorded, and `before` is called ahead of
    each."""

    def __init__(self, url):
        self.settings = {
            "PATH": os.environ["PATH"],
            "PGHOST": url.host,
            "PGPORT": str(url.port or 5432),
            "POSTGRES_USER": url.username,
            "POSTGRES_DB": url.database,
        }
        self.executed: list[tuple[str, ...]] = []
        self.before = lambda command: None

    def _run(self, name, command, given=b""):
        assert name == CONTAINER
        self.before(command)
        self.executed.append(tuple(command))
        ran = subprocess.run(command, env=self.settings, input=given, capture_output=True)
        return ran.returncode, ran.stdout, ran.stderr

    def execute_into(self, name, command, into, timeout, cap):
        code, output, errors = self._run(name, command)
        if len(output) > cap:
            raise PastCap("past the cap")
        into.write(output)
        return Executed(code, errors[-ERRORS_CAP:], len(errors) > ERRORS_CAP)

    def execute_from(self, name, command, given, timeout):
        code, output, errors = self._run(name, command, b"".join(given.pieces()))
        return Executed(code, (output + errors)[-ERRORS_CAP:], False)

    def restored(self):
        return [each for each in self.executed if "pg_restore" in each[2]]


@dataclass
class Recording:
    """A running landlord with a client's record beside its container's default database."""

    landlord: Any
    server: Server
    record: Any
    docker: LocalPostgres
    storage: FakeStorage

    @property
    def objects(self):
        return self.storage.buckets.setdefault("sds-client-a", {})

    def back_up(self, ask_id=ASK):
        source = Source("client-a", RESOURCE, CONTAINER, record=self.record.name)
        return back_up(self.landlord, source, ask_id)

    def backed_up(self):
        """The key of a backup of the record as it is."""
        answer = self.back_up()
        assert answer.status == 200, answer.reason
        assert answer.body is not None
        return answer.body["key"]

    def restore(self, key, database):
        asked = Asked("client-a", key, CONTAINER, database.name)
        return restore(self.landlord.backups, self.docker, asked)


def fill(record):
    for work in WORKS:
        for entry in every_kind(work):
            record.record().add(entry)
    for entry in about_member(MEMBER):
        record.member_record().add(entry)


@pytest.fixture
def recording(tmp_path):
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    if missing:
        pytest.skip(f"couldn't check: {', '.join(missing)} isn't on this machine")
    server = Server(read_test_address(os.environ))
    try:
        server.make_roles()
        record = server.make_database().in_service()
        fill(record)
        docker, storage = LocalPostgres(server.url), FakeStorage()
        with backing_landlord(tmp_path, storage, MOST_BYTES) as backing:
            launches = replace(backing.running.launches, docker=docker)
            landlord = types.SimpleNamespace(
                launches=launches, hosting=backing.running.hosting, backups=backing.backups
            )
            yield Recording(landlord, server, record, docker, storage)
        record.close()
    finally:
        server.drop_everything()
