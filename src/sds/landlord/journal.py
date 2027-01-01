"""The landlord's own record of each launch it started, each resource it created, and each app it
restarted, one JSON file for each in its state folder, so each outlives a restart: a launch's step
is done once, and an ended launch is never started again (rule 21). It holds no secret: names,
statuses, uuids, limits, and the replies sent, a run's output among them, from a launch that holds
no secret (D-155); never an app's logs. Each file is for the landlord's user alone, and an ended
launch's steps are forgotten.

A launch's record is `{"client", "work", "round", "number", "ended", "steps"}`, its steps each
step's number as text to the status, body, and reason of its one answer, and `"unknown": true`
for a step whose effect on the launch is unknown.

A created resource's record is in `created/`, named by the client and the landlord's name for it,
`<client>.<name>` (each a lowercase DNS label), as `created` states it, so a damaged one still says
whose it is. One written before the client was in the name is `<name>` alone, and keeps that name.
It's written once before Coolify is asked, and again with the uuid Coolify gave, so a create
asked again is never a second resource (rule 21). It's removed only when the create made nothing,
which frees the name and the share it held.

Where an app the landlord builds itself is built from is in `app-sources/`, named as a created
resource's is, `<client>.<name>`, as `app_sources` states it. It's written once the create's record
holds the name, before Coolify is asked, and removed before that record is, so a created app that's
there has one from the start. No release before the one that added it reads it.

A restart's record is in `restarts/`, named by the client and the ask id, `<client>.<ask id>`
(each a lowercase DNS label, so neither holds a dot): `{"resource", "started"}`, the app asked for
and whether the hosting answered that it started the restart. It's written before the hosting is
asked, and again once it answered, so an ask asked again with that id is never a second restart
(rule 21). Each is kept, a few bytes, since an ask id can be asked again at any time.

A backup's record is in `backups/`, named as a restart's is, `<client>.<ask id>`: the reply the
landlord gave once the dump was stored, the database's name among it (`landlord_backup`). It's
written only then, so a backup asked again with that id gives the same reply and dumps nothing
again, and one that failed is tried whole again (rule 21). It holds no dump content and no
credential. Each is kept, as a restart's is.

A migration's record is in `migrations/`, named as a restart's is, `<client>.<ask id>`:
`{"app", "resource", "command", "commit", "exit_code"}`, what the run was asked for and its
command's exit code, null until the run has ended. It's written just before Docker is asked to
start the run's container, and again once it ended, so a migration asked again with that id is
never run twice (rule 21): an ended one gives its exit code again, and one left unfinished, by a
failure from the start on, a start Docker failed among them, or a restart of the landlord, is
couldn't check each time, since it may have run. One that failed before its start was asked, in
the fetch, the build, or the container's create, has no record, so asking again tries it whole
again. Each is kept, as
a restart's is. It holds no setting's value and no output of the run.

A takeover's list and its databases' proofs (`take_over`) are in `take-overs/`, named by the client
and the app's uuid, `<client>.<uuid>`, one file for each app, which the last run that finished a
list wrote whole. No ask reads it, and no release before the one that added it does.

A takeover's move's record is in `moves/`, named by the client and the app's uuid,
`<client>.<uuid>`, as `moves` states it. The landlord holds the networks it names (`hold_moves`).
The command that moves the app writes it (`move_records`), and it's never removed.

A move of an app to the landlord's own build has its record in `build-moves/`, named by the client
and the landlord's name for the app, `<client>.<name>`, as `build_moves` states it, and beside it
the lock that the app's asks and the move's command share. Both are kept. No release before the one
that added them reads either.

A database's last good restore is in `restores/`, named by the client and the landlord's name for
the database, `<client>.<name>`, as `kept_restores` states it. The next good one takes its place. No
ask reads it, and no release before the one that added it does.

A record is on disk before it's in place, and in place on disk before its write returns, so a write
that returned outlives a crash of the server. One that can't be read or written raises
`JournalError`, which the asks answer as couldn't check.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Final

from sds.checks.json_object import object_from
from sds.landlord.replace_file import flush_folder, replace_file

CLIENT: Final = "client"
ENDED: Final = "ended"
STEPS: Final = "steps"
STATUS: Final = "status"
BODY: Final = "body"
REASON: Final = "reason"
UNKNOWN: Final = "unknown"
CREATED: Final = "created"
APP_SOURCES: Final = "app-sources"
RESTARTS: Final = "restarts"
BACKUPS: Final = "backups"
MIGRATIONS: Final = "migrations"
TAKE_OVERS: Final = "take-overs"
MOVES: Final = "moves"
BUILD_MOVES: Final = "build-moves"
# What the lock of one app's move to the landlord's build ends with.
LOCK_SUFFIX: Final = ".lock"
RESTORES: Final = "restores"
EXIT_CODE: Final = "exit_code"
# What a migration's record holds beside its exit code: what the run was asked for.
MIGRATION_KEYS: Final = frozenset({"app", "resource", "command", "commit"})
RESOURCE: Final = "resource"
STARTED: Final = "started"
BUILD_MOVE: Final = "the record of an app's move to the landlord's build"


class JournalError(Exception):
    """A launch's record can't be read or written. The message says which, never its content."""


@dataclass(frozen=True)
class RecordFile:
    """One file in `created/`, `moves/`, `build-moves/`, or `restores/`: the resource's name, or the
    app's uuid, and its client, None when the file's name doesn't give one; and what it holds, or,
    when that can't be read, None and the problem."""

    name: str
    client: str | None
    record: dict[str, Any] | None
    problem: str = ""

    @property
    def stem(self) -> str:
        """The file's name without its ending."""
        return self.name if self.client is None else f"{self.client}.{self.name}"


class Journal:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def __repr__(self) -> str:
        return f"Journal({self._folder})"

    def read(self, launch: str) -> dict[str, Any] | None:
        """The launch's record, or None when the landlord never started it."""
        path = self._folder / f"{launch}.json"
        try:
            text = path.read_text()
        except FileNotFoundError:
            # Not swallowed: no record is a launch the landlord never started, which None says.
            return None
        except (OSError, UnicodeDecodeError) as error:
            raise JournalError(f"a launch's record can't be read: {type(error).__name__}") from None
        record = object_from(text)
        if record is None or not isinstance(record.get(STEPS), dict):
            raise JournalError("a launch's record isn't one JSON object with its steps")
        return record

    def write(self, launch: str, record: dict[str, Any]) -> None:
        """Replaces the launch's record whole, so a reader sees the old one or the new one."""
        _replace(self._folder / f"{launch}.json", record, "a launch's record")

    def created_files(self) -> list[RecordFile]:
        """Each file in `created/`, a damaged one among them. `JournalError` when they can't be
        listed."""
        return self._files_in(CREATED, "the created resources' records")

    def write_created(self, name: str, record: dict[str, Any]) -> None:
        """Replaces the created resource's record, which names its client, whole."""
        stem = self._created_stem(record[CLIENT], name)
        self._write_in(CREATED, stem, record, "a created resource's record")

    def remove_created(self, client: str, name: str) -> None:
        """Removes `client`'s created resource's record, for a create that made nothing; a record
        not there is already removed."""
        stem = self._created_stem(client, name)
        self._remove_from(CREATED, stem, "a created resource's record")

    def app_source(self, client: str, name: str) -> RecordFile | None:
        """What's kept of where `client`'s app `name` is built from, a damaged one too, or None when
        the landlord doesn't build it."""
        path = self._folder / APP_SOURCES / f"{client}.{name}.json"
        try:
            path.lstat()
        except FileNotFoundError:
            # Not swallowed: no record is an app the landlord doesn't build, which None says.
            return None
        except OSError as error:
            raise JournalError(f"an app's source can't be read: {type(error).__name__}") from None
        return _record_file(path)

    def write_app_source(self, client: str, name: str, record: dict[str, Any]) -> None:
        """Replaces the record of where `client`'s app `name` is built from whole."""
        self._write_in(APP_SOURCES, f"{client}.{name}", record, "an app's source")

    def remove_app_source(self, client: str, name: str) -> None:
        """Removes it, for a create that made nothing; one not there is already removed."""
        self._remove_from(APP_SOURCES, f"{client}.{name}", "an app's source")

    def _remove_from(self, folder_name: str, name: str, what: str) -> None:
        try:
            (self._folder / folder_name / f"{name}.json").unlink(missing_ok=True)
        except OSError as error:
            raise JournalError(f"{what} can't be removed: {type(error).__name__}") from None

    def _created_stem(self, client: str, name: str) -> str:
        """What the record's file is named: the name alone for one that's there under it already,
        so a resource never has two."""
        try:
            older = (self._folder / CREATED / f"{name}.json").exists()
        except OSError as error:
            raise JournalError(
                f"a created resource's record can't be looked for: {type(error).__name__}"
            ) from None
        return name if older else f"{client}.{name}"

    def read_restart(self, client: str, ask_id: str) -> tuple[str, bool] | None:
        """The app `client`'s ask `ask_id` was for, and whether the hosting started its restart,
        or None when the ask was never made."""
        path = self._folder / RESTARTS / f"{client}.{ask_id}.json"
        try:
            text = path.read_text()
        except FileNotFoundError:
            # Not swallowed: no record is an ask never made, which None says.
            return None
        except (OSError, UnicodeDecodeError) as error:
            raise JournalError(
                f"a restart's record can't be read: {type(error).__name__}"
            ) from None
        record = object_from(text) or {}
        resource, started = record.get(RESOURCE), record.get(STARTED)
        if set(record) != {RESOURCE, STARTED} or not isinstance(resource, str):
            raise JournalError("a restart's record isn't one JSON object with its app")
        if not isinstance(started, bool):
            raise JournalError("a restart's record doesn't say whether it started")
        return resource, started

    def write_restart(self, client: str, ask_id: str, resource: str, *, started: bool) -> None:
        """Records `client`'s ask `ask_id` to restart `resource`, and whether it started."""
        record = {RESOURCE: resource, STARTED: started}
        self._write_in(RESTARTS, f"{client}.{ask_id}", record, "a restart's record")

    def read_backup(self, client: str, ask_id: str) -> dict[str, Any] | None:
        """The reply `client`'s backup ask `ask_id` was given, or None when none was stored."""
        path = self._folder / BACKUPS / f"{client}.{ask_id}.json"
        try:
            text = path.read_text()
        except FileNotFoundError:
            # Not swallowed: no record is a backup never stored, which None says.
            return None
        except (OSError, UnicodeDecodeError) as error:
            raise JournalError(f"a backup's record can't be read: {type(error).__name__}") from None
        record = object_from(text)
        if record is None or not isinstance(record.get(RESOURCE), str):
            raise JournalError("a backup's record isn't one JSON object with its database")
        return record

    def write_backup(self, client: str, ask_id: str, reply: dict[str, Any]) -> None:
        """Records the reply to `client`'s backup ask `ask_id`, once its dump is stored."""
        self._write_in(BACKUPS, f"{client}.{ask_id}", reply, "a backup's record")

    def read_migration(self, client: str, ask_id: str) -> dict[str, Any] | None:
        """What `client`'s migration ask `ask_id` was for, with its exit code, null until its run
        ended, or None when no run was started for it."""
        path = self._folder / MIGRATIONS / f"{client}.{ask_id}.json"
        try:
            text = path.read_text()
        except FileNotFoundError:
            # Not swallowed: no record is a run never started, which None says.
            return None
        except (OSError, UnicodeDecodeError) as error:
            raise JournalError(
                f"a migration's record can't be read: {type(error).__name__}"
            ) from None
        record = object_from(text) or {}
        code = record.get(EXIT_CODE)
        if set(record) != MIGRATION_KEYS | {EXIT_CODE} or not all(
            isinstance(record[key], str) for key in MIGRATION_KEYS
        ):
            raise JournalError("a migration's record isn't one JSON object with what it was for")
        if code is not None and type(code) is not int:
            raise JournalError("a migration's record doesn't say how its run ended")
        return record

    def write_migration(
        self, client: str, ask_id: str, asked: dict[str, str], exit_code: int | None
    ) -> None:
        """Records `client`'s migration ask `ask_id`, what it was for, and its exit code once its
        run ended."""
        if set(asked) != MIGRATION_KEYS:
            raise ValueError("a migration's record holds what the run was asked for")
        record = {**asked, EXIT_CODE: exit_code}
        self._write_in(MIGRATIONS, f"{client}.{ask_id}", record, "a migration's record")

    def write_take_over(self, client: str, app: str, record: dict[str, Any]) -> None:
        """Replaces what's kept of `client`'s takeover of `app`, by its uuid, whole."""
        self._write_in(TAKE_OVERS, f"{client}.{app}", record, "a takeover's list")

    def read_take_over(self, client: str, app: str) -> dict[str, Any] | None:
        """What's kept of `client`'s takeover of `app`, by its uuid, or None when nothing is."""
        path = self._folder / TAKE_OVERS / f"{client}.{app}.json"
        if not path.exists():
            return None
        file = _record_file(path)
        if file.record is None:
            raise JournalError(f"a takeover's list {file.problem}")
        return file.record

    def write_move(self, client: str, app: str, record: dict[str, Any]) -> None:
        """Replaces the record of the move of `client`'s `app`, by its uuid, whole. `move_records`
        alone writes one, once it has judged it."""
        self._write_in(MOVES, f"{client}.{app}", record, "a move's record")

    def move_files(self) -> list[RecordFile]:
        """Each file in `moves/`, a damaged one among them. `JournalError` when they can't be
        listed."""
        return self._files_in(MOVES, "the moves' records")

    def write_build_move(self, client: str, app: str, record: dict[str, Any]) -> None:
        """Replaces the record of the move of `client`'s app named `app` to the landlord's build
        whole. `build_moves` alone writes one, once it has judged it."""
        self._write_in(BUILD_MOVES, f"{client}.{app}", record, BUILD_MOVE)

    def build_move_files(self) -> list[RecordFile]:
        """Each file in `build-moves/`, a damaged one among them. `JournalError` when they can't be
        listed."""
        return self._files_in(BUILD_MOVES, "the records of moves to the landlord's build")

    def build_move_lock(self, client: str, app: str) -> IO[str]:
        """The open file whose lock the app's asks and its move's command share."""
        try:
            self._folder_for(BUILD_MOVES)
            return (self._folder / BUILD_MOVES / f"{client}.{app}{LOCK_SUFFIX}").open("a")
        except OSError as error:
            raise JournalError(
                f"the lock of an app's move can't be opened: {type(error).__name__}"
            ) from None

    def write_restore(self, client: str, database: str, record: dict[str, Any]) -> None:
        """Replaces the record of the last good restore of `client`'s `database` whole."""
        self._write_in(RESTORES, f"{client}.{database}", record, "a restore's record")

    def restore_files(self) -> list[RecordFile]:
        """Each file in `restores/`, a damaged one among them. `JournalError` when they can't be
        listed."""
        return self._files_in(RESTORES, "the restores' records")

    def _files_in(self, folder_name: str, what: str) -> list[RecordFile]:
        try:
            # `iterdir`, not `glob`, which passes over a folder it can't list as if it were empty.
            paths = sorted((self._folder / folder_name).iterdir())
        except FileNotFoundError:
            # Not swallowed: no folder is a landlord that has no such record yet.
            return []
        except OSError as error:
            raise JournalError(f"{what} can't be listed: {type(error).__name__}") from None
        return [_record_file(path) for path in paths if path.suffix == ".json"]

    def _write_in(self, folder_name: str, name: str, record: dict[str, Any], what: str) -> None:
        try:
            self._folder_for(folder_name)
        except OSError as error:
            raise JournalError(f"{what} can't be written: {type(error).__name__}") from None
        _replace(self._folder / folder_name / f"{name}.json", record, what)

    def _folder_for(self, folder_name: str) -> None:
        (self._folder / folder_name).mkdir(mode=0o700, exist_ok=True)
        # Each time, since the write that made the folder may have stopped before its flush.
        flush_folder(self._folder)


def _record_file(path: Path) -> RecordFile:
    client, dot, name = path.stem.partition(".")
    if not dot:
        client, name = None, path.stem
    try:
        record = object_from(path.read_text())
    except (OSError, UnicodeDecodeError) as error:
        # Not swallowed: the reader of the records gives the problem as couldn't check.
        return RecordFile(name, client, None, f"can't be read: {type(error).__name__}")
    return RecordFile(name, client, record, "isn't one JSON object" if record is None else "")


def _replace(path: Path, record: dict[str, Any], what: str) -> None:
    try:
        replace_file(path, json.dumps(record).encode())
    except OSError as error:
        raise JournalError(f"{what} can't be written: {type(error).__name__}") from None
