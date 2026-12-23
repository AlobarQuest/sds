"""Restores one backup of a client's record into an empty database, and checks it. A person runs it
inside the landlord's own container, as its user (`docs/operations/restore.md`):

    python -m sds.landlord.restore --client <name> --backup <key> --container <name> \\
        --database <name>

It isn't an ask and has no address, so no instance can restore anything. It uses the client's own
bucket and credential, and the hosting's own access to the database, so no password is asked for.

1. It refuses a container that holds the live record, or a member's database, of any client on the
   landlord's list (`live_databases`). With no good list in place it can't tell, so it's couldn't
   check.
2. It reads the backup's manifest (`record_manifest`).
3. It says what it will restore, and where, in one log line.
4. It refuses a database that holds anything, before the download, and again just before writing to
   it. It never drops, empties, or makes one.
5. It downloads the dump to a file, a piece at a time, and checks its size and SHA-256.
6. It restores all of it, or none of it, with its owners, grants, and triggers. When `pg_restore`
   was killed, or couldn't reach the database or lost it, nothing says which, so it's couldn't
   check, and a person looks at what the database holds.
7. It asks the restored database what it holds, and compares that with the manifest: each table's
   rows, and its newest row's key and time.

Its last log line gives the answer, with a reason unless it passed: passed, exit 0; failed, exit 1,
when the container is a live one, the database isn't empty, the dump isn't the one the manifest
names, the restore was undone, or what was restored isn't what was backed up; or couldn't check,
exit 3. Run again after it passed, it refuses the database, which isn't empty now, so a second run
does no harm (rule 21). No line holds an entry's content, a credential, or a tool's own text (rule
23).
"""

import argparse
import io
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Final, NoReturn

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.landlord_backup import key_time
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.__main__ import landlord_from
from sds.landlord.backup_settings import (
    MOST_DUMP_SECONDS,
    Backups,
    read_buckets,
    read_storage_credential,
)
from sds.landlord.backups import NO_BACKUPS, NO_BUCKET
from sds.landlord.client_list import ClientList
from sds.landlord.clients import ListError
from sds.landlord.docker_input import DockerWithInput
from sds.landlord.dumps import DumpFailed, dump_file
from sds.landlord.journal import JournalError
from sds.landlord.live_databases import InspectingDocker, live_database
from sds.landlord.logs import log
from sds.landlord.postgres_commands import (
    DATABASE_NAME,
    count_command,
    describe_command,
    failed_reason,
    restore_command,
    restore_is_undone,
)
from sds.landlord.record_manifest import (
    MOST_MANIFEST,
    ROWS,
    Manifest,
    differences,
    manifest_from,
    manifest_key,
    tables_from,
)
from sds.landlord.settings import SettingError, settings_from
from sds.landlord.vendors import PastCap, RestoringDocker, VendorFailed

CHECK: Final = "the restore"
LOOK: Final = "look at what the database holds before another try"
EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


class _Ended(Exception):
    """The restore can't go on: its answer, failed or couldn't check, and the reason."""

    def __init__(self, answer: Answer, reason: str) -> None:
        super().__init__(reason)
        self.result = Result(CHECK, answer, reason)


@dataclass(frozen=True)
class Asked:
    """What a person asked to restore, and where: a backup of `client`'s by its key, into
    `database` in `container`."""

    client: str
    backup: str
    container: str
    database: str


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _Ended(Answer.COULDNT_CHECK, message)


def main(arguments: Sequence[str], environment: Mapping[str, str]) -> int:
    try:
        asked = _asked(arguments)
        settings = settings_from(environment)
        docker = DockerWithInput(str(settings.docker_socket))
        landlord = landlord_from(settings, https_sender(), docker)
        if landlord.backups is None:
            raise _Ended(Answer.COULDNT_CHECK, NO_BACKUPS)
        result = restore(landlord.backups, landlord.clients, docker, asked)
    except _Ended as ended:
        result = ended.result
    except SettingError as error:
        # Not swallowed: said as couldn't check. Its text names settings, and no value.
        result = Result(CHECK, Answer.COULDNT_CHECK, str(error))
    log("restore ended", answer=result.answer.value, reason=result.reason)
    return EXIT_CODES[result.answer]


def _asked(arguments: Sequence[str]) -> Asked:
    parser = _Parser(prog="python -m sds.landlord.restore", description="Restore a record's backup")
    parser.add_argument("--client", required=True, help="the client whose bucket holds the backup")
    parser.add_argument("--backup", required=True, help="the dump's key in the bucket")
    parser.add_argument("--container", required=True, help="the database server's container")
    parser.add_argument("--database", required=True, help="the empty database to restore into")
    given = parser.parse_args(arguments)
    if not is_a_name(given.client) or not is_a_name(given.container):
        raise _Ended(Answer.COULDNT_CHECK, "the client or the container isn't a lowercase name")
    if DATABASE_NAME.fullmatch(given.database) is None:
        raise _Ended(Answer.COULDNT_CHECK, "the database's name isn't one the landlord names")
    if key_time(given.backup.partition("/")[0], given.backup) is None:
        raise _Ended(Answer.COULDNT_CHECK, "the backup isn't a dump's key")
    return Asked(given.client, given.backup, given.container, given.database)


def restore(
    backups: Backups, clients: ClientList, docker: InspectingDocker, asked: Asked
) -> Result:
    """Restores what's `asked` and checks it."""
    try:
        _refuse_if_live(clients, docker, asked)
        with dump_file(backups.dumps) as file:
            manifest = _download(backups, docker, asked, file)
            # Again, since the download can take long enough for something to be put there.
            _refuse_unless_empty(docker, asked)
            _restore(docker, asked, FileBody(file, manifest.size))
        return _compared(docker, asked, manifest)
    except _Ended as ended:
        return ended.result
    except (ListError, JournalError, VendorFailed, DumpFailed) as error:
        # Not swallowed: couldn't check, with its reason, which holds no secret.
        return Result(CHECK, Answer.COULDNT_CHECK, str(error))


def _refuse_if_live(clients: ClientList, docker: InspectingDocker, asked: Asked) -> None:
    # The last good list, which an ask falls back to, may not name a database the one in place does.
    in_place = clients.in_place()
    if in_place.answer is not Answer.PASSED:
        reason = f"the landlord's list can't say which databases are live: {in_place.reason}"
        raise _Ended(Answer.COULDNT_CHECK, reason)
    whose = live_database(clients.read(), docker, asked.container)
    if whose is not None:
        raise _Ended(Answer.FAILED, f"the container is {whose}; nothing is written")


def _download(backups: Backups, docker: RestoringDocker, asked: Asked, file: IO[bytes]) -> Manifest:
    """Writes the backup into `file`, once the database is known to be empty, and checks it."""
    bucket = read_buckets(backups.settings.buckets).get(asked.client)
    if bucket is None:
        raise _Ended(Answer.COULDNT_CHECK, NO_BUCKET)
    credential = read_storage_credential(bucket)
    if isinstance(credential, str):
        raise _Ended(Answer.COULDNT_CHECK, credential)
    stored = backups.storage.get(bucket.name, credential, manifest_key(asked.backup), MOST_MANIFEST)
    manifest = manifest_from(stored)
    if manifest is None:
        raise _Ended(Answer.COULDNT_CHECK, "the backup's manifest isn't one")
    log(
        "restoring a backup",
        client=asked.client,
        backup=asked.backup,
        size=manifest.size,
        rows={name: table[ROWS] for name, table in manifest.tables.items()},
        container=asked.container,
        database=asked.database,
    )
    _refuse_unless_empty(docker, asked)
    backups.storage.get_into(bucket.name, credential, asked.backup, manifest.size, file)
    sha256 = FileBody(file, manifest.size).sha256().hex()
    if sha256 != manifest.sha256:
        raise _Ended(Answer.FAILED, "the dump isn't the one its manifest names; nothing is written")
    return manifest


def _refuse_unless_empty(docker: RestoringDocker, asked: Asked) -> None:
    held = _asked_of_it(docker, asked, count_command(asked.database, MOST_DUMP_SECONDS)).strip()
    if not held.isdigit():
        raise _Ended(Answer.COULDNT_CHECK, "the database didn't say whether it's empty")
    if int(held) != 0:
        raise _Ended(Answer.FAILED, "the database isn't empty; nothing is written")


def _restore(docker: RestoringDocker, asked: Asked, dump: FileBody) -> None:
    command = restore_command(asked.database, MOST_DUMP_SECONDS)
    try:
        ran = docker.execute_from(asked.container, command, dump, MOST_DUMP_SECONDS)
    except VendorFailed as error:
        raise _Ended(Answer.COULDNT_CHECK, f"{error}; {LOOK}") from None
    if ran.exit_code == 0:
        return
    reason = failed_reason("pg_restore", ran.exit_code, ran.output)
    if not restore_is_undone(ran.exit_code, ran.output):
        raise _Ended(Answer.COULDNT_CHECK, f"{reason}; {LOOK}")
    raise _Ended(Answer.FAILED, f"{reason}; what it had written is undone")


def _compared(docker: RestoringDocker, asked: Asked, manifest: Manifest) -> Result:
    try:
        line = _asked_of_it(docker, asked, describe_command(asked.database, MOST_DUMP_SECONDS))
    except (VendorFailed, _Ended) as error:
        reason = f"the backup is restored, but couldn't be compared with its manifest: {error}"
        return Result(CHECK, Answer.COULDNT_CHECK, reason)
    tables = tables_from(line)
    if tables is None:
        return Result(CHECK, Answer.FAILED, "what was restored isn't a record")
    if found := differences(manifest.tables, tables):
        return Result(CHECK, Answer.FAILED, "; ".join(found))
    return Result(CHECK, Answer.PASSED)


def _asked_of_it(docker: RestoringDocker, asked: Asked, command: tuple[str, ...]) -> bytes:
    """What the database answers to one of the landlord's own queries."""
    into = io.BytesIO()
    try:
        ran = docker.execute_into(asked.container, command, into, MOST_DUMP_SECONDS, MOST_MANIFEST)
    except PastCap:
        raise _Ended(Answer.COULDNT_CHECK, "the database's answer ran past its cap") from None
    if ran.exit_code != 0:
        reason = failed_reason("psql", ran.exit_code, ran.output)
        raise _Ended(Answer.COULDNT_CHECK, reason)
    return into.getvalue()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
