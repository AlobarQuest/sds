"""Restores one backup of a client's record, or of a member's database, into an empty database, and
checks it. A person runs it inside the landlord's own container, as its user
(`docs/operations/restore.md`):

    python -m sds.landlord.restore --client <name> --backup <key> --container <name> \\
        --database <name>

It isn't an ask and has no address, so no instance can restore anything. It uses the client's own
bucket and credential, and the hosting's own access to the database, so no password is asked for.

1. It refuses a container that holds the live record, or a member's database, of any client on the
   landlord's list (`live_databases`). With no good list in place it can't tell, so it's couldn't
   check.
2. It finds what the backup should be: a record's from its manifest (`record_manifest`), and a
   member's database's, which has none, from the reply the landlord kept when it stored it
   (`journal`): its size and SHA-256.
3. It says what it will restore, and where, in one log line.
4. It refuses a database that holds anything, before the download, and again just before writing to
   it. It never drops, empties, or makes one.
5. It downloads the dump to a file, a piece at a time, and checks its size and SHA-256.
6. It restores all of it, or none of it, with its owners, grants, and triggers. When `pg_restore`
   was killed, or couldn't reach the database or lost it, nothing says which, so it's couldn't
   check, and a person looks at what the database holds.
7. It asks the restored database what it holds, and compares a record's with the manifest: each
   table's rows, and its newest row's key and time. A member's database has no counts to compare, so
   it has to hold a table, and the answer says that no rows were compared.
8. It keeps a good restore as that database's last one (`kept_restores`). When that can't be kept,
   it's couldn't check, since nothing would show it was done.

Its last log line gives the answer, with a reason unless it passed: passed, exit 0; failed, exit 1,
when the container is a live one, the database isn't empty, the dump isn't the one the manifest
names, the restore was undone, or what was restored isn't what was backed up; or couldn't check,
exit 3. Run again after it passed, it refuses the database, which isn't empty now, so a second run
does no harm (rule 21). No line holds an entry's content, a credential, or a tool's own text (rule
23).
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Final, NoReturn

from sds.checks.json_text import compact_text
from sds.checks.result import Answer, Result
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.landlord_backup import (
    BACKED_UP_STATUS,
    KEY_SUFFIX,
    backup_answer_from,
    key_time,
)
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.__main__ import landlord_from
from sds.landlord.asks import Landlord
from sds.landlord.backup_settings import MOST_DUMP_SECONDS, Backups
from sds.landlord.backups import NO_BACKUPS
from sds.landlord.client_list import ClientList
from sds.landlord.clients import NOBODYS, ListError
from sds.landlord.docker_input import DockerWithInput
from sds.landlord.dumps import DumpFailed, dump_file
from sds.landlord.journal import JournalError
from sds.landlord.kept_restores import Restored, keep
from sds.landlord.live_databases import InspectingDocker, live_database
from sds.landlord.logs import log
from sds.landlord.postgres_commands import (
    DATABASE_NAME,
    count_command,
    describe_command,
    failed_reason,
    restore_command,
    restore_is_undone,
    rows_command,
)
from sds.landlord.record_manifest import (
    MOST_COUNTED_LINE,
    ROWS,
    Tables,
    differences,
    rows_from,
    tables_from,
)
from sds.landlord.settings import SettingError, settings_from
from sds.landlord.source_database import asked_of
from sds.landlord.stored_backups import StoredBackup, stored_backup
from sds.landlord.vendors import RestoringDocker, VendorFailed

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

    @property
    def backs_up(self) -> str:
        """The landlord's name for the database the backup is of."""
        return self.backup.partition("/")[0]


@dataclass(frozen=True)
class _Backup:
    """What the backup should be: its size, its SHA-256, and, for a record's, what its tables held;
    None for a member's database."""

    size: int
    sha256: str
    tables: Tables | None


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _Ended(Answer.COULDNT_CHECK, message)


def main(arguments: Sequence[str], environment: Mapping[str, str]) -> int:
    try:
        asked = _asked(arguments)
        settings = settings_from(environment)
        docker = DockerWithInput(str(settings.docker_socket))
        landlord = landlord_from(settings, https_sender(), docker)
        result = restore(landlord, docker, asked)
    except _Ended as ended:
        result = ended.result
    except SettingError as error:
        # Not swallowed: said as couldn't check. Its text names settings, and no value.
        result = Result(CHECK, Answer.COULDNT_CHECK, str(error))
    log(
        "restore ended",
        answer=result.answer.value,
        reason=result.reason,
        examined=result.examined,
    )
    return EXIT_CODES[result.answer]


def _asked(arguments: Sequence[str]) -> Asked:
    parser = _Parser(prog="python -m sds.landlord.restore", description="Restore a backup")
    parser.add_argument("--client", required=True, help="the client whose bucket holds the backup")
    parser.add_argument("--backup", required=True, help="the dump's key in the bucket")
    parser.add_argument("--container", required=True, help="the database server's container")
    parser.add_argument("--database", required=True, help="the empty database to restore into")
    given = parser.parse_args(arguments)
    asked = Asked(given.client, given.backup, given.container, given.database)
    if not is_a_name(given.client) or not is_a_name(given.container):
        raise _Ended(Answer.COULDNT_CHECK, "the client or the container isn't a lowercase name")
    if DATABASE_NAME.fullmatch(given.database) is None:
        raise _Ended(Answer.COULDNT_CHECK, "the database's name isn't one the landlord names")
    if key_time(asked.backs_up, asked.backup) is None:
        raise _Ended(Answer.COULDNT_CHECK, "the backup isn't a dump's key")
    return asked


def restore(landlord: Landlord, docker: InspectingDocker, asked: Asked) -> Result:
    """Restores what's `asked`, checks it, and keeps it when it's good."""
    backups = landlord.backups
    if backups is None:
        return Result(CHECK, Answer.COULDNT_CHECK, NO_BACKUPS)
    try:
        _refuse_if_live(landlord.clients, docker, asked)
        with dump_file(backups.dumps) as file:
            backup = _download(landlord, backups, docker, asked, file)
            # Again, since the download can take long enough for something to be put there.
            _refuse_unless_empty(docker, asked)
            _restore(docker, asked, FileBody(file, backup.size))
        result = _compared(docker, asked, backup)
        if result.answer is Answer.PASSED:
            _keep(landlord, asked, backup)
        return result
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


def _keep(landlord: Landlord, asked: Asked, backup: _Backup) -> None:
    now = landlord.launches.now()
    try:
        keep(landlord.launches.journal, Restored(asked.client, asked.backs_up, backup.sha256, now))
    except JournalError as error:
        reason = f"the backup restored and is good, but that couldn't be kept: {error}"
        raise _Ended(Answer.COULDNT_CHECK, reason) from None


def _backup_of(landlord: Landlord, asked: Asked, stored: StoredBackup) -> _Backup:
    """What the backup should be, by its manifest, or, for a member's database on the landlord's
    list, by the reply kept when it was stored."""
    if asked.backs_up not in landlord.clients.read().get(asked.client, NOBODYS).databases:
        manifest = stored.manifest()
        return _Backup(manifest.size, manifest.sha256, manifest.tables)
    ask_id = asked.backup.removesuffix(KEY_SUFFIX).rpartition(".")[2]
    reply = landlord.launches.journal.read_backup(asked.client, ask_id)
    if reply is None:
        raise _Ended(Answer.COULDNT_CHECK, "the landlord keeps no reply that says what it stored")
    given = compact_text(reply).encode()
    kept = backup_answer_from(BACKED_UP_STATUS, given, asked.backs_up, ask_id).backup
    if kept is None or kept.key != asked.backup:
        raise _Ended(Answer.COULDNT_CHECK, "the landlord's kept reply isn't of that backup")
    return _Backup(kept.size, kept.sha256, None)


def _download(
    landlord: Landlord, backups: Backups, docker: RestoringDocker, asked: Asked, file: IO[bytes]
) -> _Backup:
    """Writes the backup into `file`, once the database is known to be empty, and checks it."""
    stored = stored_backup(backups, asked.client, asked.backup)
    backup = _backup_of(landlord, asked, stored)
    rows = {name: table[ROWS] for name, table in (backup.tables or {}).items()}
    log(
        "restoring a backup",
        client=asked.client,
        backup=asked.backup,
        size=backup.size,
        rows=rows,
        container=asked.container,
        database=asked.database,
    )
    _refuse_unless_empty(docker, asked)
    if not stored.download(backup.size, backup.sha256, file):
        raise _Ended(Answer.FAILED, "the dump isn't the one that was stored; nothing is written")
    return backup


def _refuse_unless_empty(docker: RestoringDocker, asked: Asked) -> None:
    held = _answer_of(docker, asked, count_command(asked.database, MOST_DUMP_SECONDS)).strip()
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


def _compared(docker: RestoringDocker, asked: Asked, backup: _Backup) -> Result:
    counts = rows_command if backup.tables is None else describe_command
    try:
        line = _answer_of(docker, asked, counts(asked.database, MOST_DUMP_SECONDS))
    except VendorFailed as error:
        reason = f"the backup is restored, but what it holds couldn't be read: {error}"
        return Result(CHECK, Answer.COULDNT_CHECK, reason)
    if backup.tables is None:
        return _holds_tables(rows_from(line))
    tables = tables_from(line)
    if tables is None:
        return Result(CHECK, Answer.FAILED, "what was restored isn't a record")
    if found := differences(backup.tables, tables):
        return Result(CHECK, Answer.FAILED, "; ".join(found))
    return Result(CHECK, Answer.PASSED)


def _holds_tables(tables: Tables | None) -> Result:
    """The answer for a member's database, by the tables it holds now."""
    if not tables:
        reason = "it restored, but the database gave no table, so nothing shows that it's whole"
        return Result(CHECK, Answer.COULDNT_CHECK, reason)
    examined = f"{len(tables)} tables; a member's backup keeps no rows to compare"
    return Result(CHECK, Answer.PASSED, examined=examined)


def _answer_of(docker: RestoringDocker, asked: Asked, command: tuple[str, ...]) -> bytes:
    """What the database answers to one of the landlord's own queries."""
    return asked_of(docker, asked.container, command, MOST_DUMP_SECONDS, MOST_COUNTED_LINE)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
