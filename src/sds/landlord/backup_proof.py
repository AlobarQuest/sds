"""Proves that a backup of one database restores, for a takeover (`take_over`), and changes nothing
in the database it's of.

1. It checks that the server has room for the copy, beside what the landlord keeps free.
2. It backs the database up through the path every backup takes (`backups`), into the client's own
   bucket, with each table's rows counted in the dump's own snapshot.
3. It reads that backup back from the bucket, and checks its size and SHA-256.
4. It names, and then makes, a throwaway container: the image the database runs, by its digest, on
   no network, with limits. It makes the database's roles there, with no password, and an empty
   database.
5. It restores the backup there, owners and grants too, and compares each table's rows.
6. It removes the container and its volume, whether the proof passed, failed, or was interrupted.

Passed is every table there with as many rows as the source had. Failed is a table that differs, a
backup that isn't the one stored, or one `pg_restore` refuses. Everything else is couldn't check:
a step that couldn't run, a restore the throwaway server couldn't hold or wasn't set up for, a
database with no tables, since nothing was compared, and a server that holds another database with
something in it, which the backup doesn't.

A run that was killed leaves its container, labelled and named as a proof's. The next run removes it
(`remove_left`), and so does the reaper once it's past its time limit.
"""

import io
import secrets
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Final

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.landlord_backup import BACKED_UP_STATUS, KEY_KEY, SHA256_KEY
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY
from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.asks import Landlord
from sds.landlord.backup_settings import MOST_DUMP_SECONDS, Backups
from sds.landlord.backups import back_up
from sds.landlord.clients import ListError
from sds.landlord.docker import MIB
from sds.landlord.docker_proof import NewProof, ProofDocker
from sds.landlord.dumps import DumpFailed, Source, dump_file
from sds.landlord.health_checks import free_disk
from sds.landlord.launches import EXPIRES_LABEL, KIND_PROOF, LABEL, is_the_landlords
from sds.landlord.logs import log
from sds.landlord.postgres_commands import (
    count_command,
    failed_reason,
    is_the_servers,
    restore_command,
    restore_is_undone,
    rows_command,
)
from sds.landlord.proof_commands import prepare_command, preparing, ready_command
from sds.landlord.record_manifest import (
    MOST_COUNTED_LINE,
    ROWS,
    Manifest,
    differences,
    rows_from,
)
from sds.landlord.source_database import MOST_ANSWER, SourceDatabase, asked_of
from sds.landlord.stored_backups import stored_backup
from sds.landlord.vendors import VendorFailed

CPU_MILLICORES: Final = 1000
MEMORY_MIB: Final = 1024
READY_SECONDS: Final = 120
STEP_SECONDS: Final = 60
# Longer than every step in the container may take, so the reaper never removes one in use.
TIME_LIMIT: Final = timedelta(
    seconds=READY_SECONDS + 2 * STEP_SECONDS + 2 * MOST_DUMP_SECONDS + 600
)
# A server that lets in whoever is in its container, where nobody else is: it's on no network.
ENVIRONMENT: Final = {"POSTGRES_USER": "postgres", "POSTGRES_HOST_AUTH_METHOD": "trust"}


class _Failed(Exception):
    """The backup isn't good. The message says why."""


@dataclass(frozen=True)
class Proof:
    """One database's answer; its backup, as the landlord's reply gives it, if one was stored; and
    the tables compared, each with the rows the source had."""

    database: str
    result: Result
    backup: Mapping[str, Any] = field(default_factory=dict)
    tables: Mapping[str, int] = field(default_factory=dict)

    def as_kept(self) -> dict[str, Any]:
        given = {"answer": self.result.answer.value, "reason": self.result.reason}
        backup, tables = dict(self.backup), dict(self.tables)
        return {"database": self.database, **given, "backup": backup, "tables": tables}


@dataclass(frozen=True)
class Prover:
    landlord: Landlord
    backups: Backups
    docker: ProofDocker
    # What the landlord keeps free of the storage the copy goes on, in MiB.
    kept_free_mib: int

    def prove(self, client: str, source: SourceDatabase) -> Proof:
        """Backs `source` up into `client`'s bucket, and proves that the backup restores."""
        check, backup, compared = f"the backup of {source.uuid}", {}, {}
        try:
            self._check_room(source)
            backup = self._back_up(client, source)
            stored = stored_backup(self.backups, client, backup[KEY_KEY])
            manifest = stored.manifest(counted=True)
            with dump_file(self.backups.dumps) as file:
                is_it = manifest.sha256 == backup[SHA256_KEY] and stored.download(
                    manifest.size, manifest.sha256, file
                )
                if not is_it:
                    raise _Failed("the backup read back isn't the one that was stored")
                restored = self._restored(source, FileBody(file, manifest.size))
            compared = {name: table[ROWS] for name, table in manifest.tables.items()}
            if found := differences(manifest.tables, restored):
                raise _Failed("; ".join(found))
            result = _judged(check, source, manifest)
        except _Failed as error:
            # Not swallowed: failed, with the reason.
            result = Result(check, Answer.FAILED, str(error))
        except (ListError, VendorFailed, DumpFailed) as error:
            # Not swallowed: couldn't check, with its reason, which holds no secret.
            result = Result(check, Answer.COULDNT_CHECK, str(error))
        return Proof(source.uuid, result, backup, compared)

    def _check_room(self, source: SourceDatabase) -> None:
        # The copy and its dump take at most about twice what the database does.
        needed = self.kept_free_mib + 2 * source.size // MIB
        room = free_disk(self.backups.dumps.parent, needed)
        if room.answer is not Answer.PASSED:
            raise VendorFailed(f"there's no room known for the copy: {room.reason}")

    def _back_up(self, client: str, source: SourceDatabase) -> dict[str, Any]:
        named = Source(client, source.uuid, source.uuid, counted=True)
        answer = back_up(self.landlord, named, secrets.token_hex(16))
        body = answer.body or {}
        if answer.status != BACKED_UP_STATUS:
            raise VendorFailed(f"it couldn't be backed up: {answer.reason or body[REFUSED_KEY]}")
        return dict(body)

    def _restored(self, source: SourceDatabase, dump: FileBody) -> Mapping[str, Any]:
        """The rows of each table of the copy, once the dump is restored into it."""
        with self._throwaway(source) as container:
            database = container.replace("-", "_")
            self._until_ready(container)
            self._feed(container, prepare_command(STEP_SECONDS), preparing(database, source.roles))
            count = count_command(database, STEP_SECONDS)
            if asked_of(self.docker, container, count, STEP_SECONDS).strip() != b"0":
                raise VendorFailed("the throwaway database wasn't empty")
            command = restore_command(database, MOST_DUMP_SECONDS)
            ran = self.docker.execute_from(container, command, dump, MOST_DUMP_SECONDS)
            if ran.exit_code != 0:
                reason = failed_reason("pg_restore", ran.exit_code, ran.output)
                undone = restore_is_undone(ran.exit_code, ran.output)
                refused = undone and not is_the_servers(ran.output)
                raise _Failed(reason) if refused else VendorFailed(reason)
            rows = rows_command(database, MOST_DUMP_SECONDS)
            line = asked_of(self.docker, container, rows, MOST_DUMP_SECONDS, MOST_COUNTED_LINE)
        restored = rows_from(line)
        if restored is None:
            raise VendorFailed("the restored database didn't say what its tables hold")
        return restored

    @contextmanager
    def _throwaway(self, source: SourceDatabase) -> Iterator[str]:
        name = f"proof-{secrets.token_hex(16)}"
        expires = self.landlord.launches.now() + TIME_LIMIT
        labels = {LABEL: KIND_PROOF, EXPIRES_LABEL: expires.isoformat()}
        new = NewProof(source.image, ENVIRONMENT, labels, CPU_MILLICORES, MEMORY_MIB)
        log(
            "making a throwaway container, which is removed with its data once the proof ends",
            name=name,
            image=source.image,
            database=source.uuid,
        )
        try:
            self.docker.create_proof(name, new)
            self.docker.start(name)
            yield name
        finally:
            _remove(self.docker, name, "the proof has ended")

    def _until_ready(self, container: str) -> None:
        for _ in range(READY_SECONDS):
            ran = self.docker.execute_into(
                container, ready_command(STEP_SECONDS), io.BytesIO(), STEP_SECONDS, MOST_ANSWER
            )
            if ran.exit_code == 0:
                return
            time.sleep(1.0)
        raise VendorFailed("the throwaway database wasn't ready in time")

    def _feed(self, container: str, command: tuple[str, ...], given: bytes) -> None:
        body = FileBody(io.BytesIO(given), len(given))
        ran = self.docker.execute_from(container, command, body, STEP_SECONDS)
        if ran.exit_code != 0:
            raise VendorFailed(failed_reason("psql", ran.exit_code, ran.output))


def _judged(check: str, source: SourceDatabase, manifest: Manifest) -> Result:
    """The answer once every table there is was found the same."""
    if source.others:
        reason = f"its server holds databases the backup doesn't: {', '.join(source.others)}"
        return Result(check, Answer.COULDNT_CHECK, reason)
    if not manifest.tables:
        reason = "the database has no tables, so nothing was compared"
        return Result(check, Answer.COULDNT_CHECK, reason)
    return Result(check, Answer.PASSED, examined=f"{len(manifest.tables)} tables compared")


def remove_left(docker: ProofDocker) -> None:
    """Removes each throwaway container a killed run left. The caller holds the takeover's lock, so
    none is in use."""
    for each in docker.containers(LABEL):
        if each.labels.get(LABEL) == KIND_PROOF and is_the_landlords(each):
            _remove(docker, each.name, "a proof that was killed left it")


def _remove(docker: ProofDocker, name: str, why: str) -> None:
    log(f"removing a throwaway container and its data: {why}", name=name)
    try:
        docker.remove_container(name)
    except VendorFailed as error:
        # Not swallowed: logged by name. The next run removes it, or the reaper does.
        log("a throwaway container can't be removed yet", name=name, reason=str(error))
