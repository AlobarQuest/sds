"""One database's dump, on the landlord's disk: what's dumped (`Source`), and its file.

- A member's database is its container's default one. A client's record is the database the landlord
  names in its container, since the server's kit makes it beside the default one. That name is from
  the landlord's own list, never from an ask.
- The dump runs in the database's container, which Coolify names by the database's uuid
  (`postgres_commands`). It's stopped at the time limit there, and the landlord stops reading then
  too. It's also stopped there one byte past the cap on its size, and the landlord reads to its end,
  so a dump that's refused has ended: Docker would run one the landlord stopped reading to its end.
  The end of its standard error is read, capped, and a dump that fails gives a fixed reason
  (`failed_reason`): never its text, which can quote the database.
- A dump's file is in the landlord's own folder with no name there, so nothing else opens it, and
  nothing is left of it whatever happens. A record's starts with the one line that says what the
  record held at the dump's own moment (`record_manifest`), which isn't part of the dump.
"""

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.backup_settings import BackupSettings
from sds.landlord.postgres_commands import failed_reason, pg_dump_command, record_dump_command
from sds.landlord.record_manifest import MOST_MANIFEST, Tables, tables_from
from sds.landlord.vendors import DumpingDocker, PastCap


class DumpFailed(Exception):
    """The dump gave nothing to store. The message is the reason, which never holds the dump."""


@dataclass(frozen=True)
class Source:
    """One database to back up: whose it is, the landlord's name for it, its container, and, for a
    client's record, its database's name there; none for a member's database."""

    client: str
    resource: str
    container: str
    record: str | None = None

    def dump_command(self, seconds: int, most_bytes: int) -> tuple[str, ...]:
        if self.record is None:
            return pg_dump_command(seconds, most_bytes)
        return record_dump_command(self.record, seconds, most_bytes)

    def days_kept(self, settings: BackupSettings) -> int:
        return settings.retention_days if self.record is None else settings.record_retention_days


@dataclass(frozen=True)
class Dump:
    """A finished dump in its file, and what the record held, none for a member's database."""

    body: FileBody
    sha256: str
    tables: Tables | None


@contextmanager
def dump_file(folder: Path) -> Iterator[IO[bytes]]:
    """A new file for a dump in `folder`, for the landlord's user alone. It's gone once this ends,
    or once the landlord does. An `OSError` of the file's is `DumpFailed`, its closing's too: a full
    disk refuses the last bytes there a second time."""
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder) as file:
            yield file
    except OSError as error:
        raise DumpFailed(f"the dump's file failed: {type(error).__name__}") from None


def dump_into(
    file: IO[bytes], docker: DumpingDocker, settings: BackupSettings, source: Source
) -> Dump:
    """Dumps `source` into `file`, a `dump_file`, or `DumpFailed`. Past the cap on a dump's size,
    `PastCap`."""
    most = settings.most_bytes
    command = source.dump_command(settings.seconds, most)
    ran = docker.execute_into(source.container, command, file, settings.seconds, most + 1)
    size = file.seek(0, os.SEEK_END)
    if size > most:
        # Before its exit code, which says only that it was cut off.
        raise PastCap(f"the dump ran past {most} bytes")
    if ran.exit_code != 0:
        # A record's `pg_dump` runs under `psql`, whose exit code this is.
        tool = "pg_dump" if source.record is None else "psql, for the record's dump,"
        raise DumpFailed(failed_reason(tool, ran.exit_code, ran.output))
    file.seek(0)
    line = b"" if source.record is None else file.readline(MOST_MANIFEST)
    body = FileBody(file, size - len(line), start=len(line))
    sha256 = body.sha256().hex()
    if not body.size:
        raise DumpFailed("pg_dump wrote nothing")
    if source.record is None:
        return Dump(body, sha256, None)
    tables = tables_from(line)
    if tables is None:
        raise DumpFailed("the database didn't say what a record holds")
    return Dump(body, sha256, tables)
