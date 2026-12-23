"""The landlord's own state, copied off the server each night, into a bucket of its own with a
credential of its own (`backup_settings`, the buckets file's `[landlord]`). `state_files` says what
goes in, `state_archive` how it's stored, and `restore_state` puts one back.

- One good copy for each night, which begins at `NIGHT`, UTC. A pass (`copy_when_due`) makes it as
  soon as it's due, so a night missed while the landlord was down is made up when it starts, and one
  that failed is tried again at the next pass (rule 21). A second copy in a night is one more, under
  a key of its own.
- It's one of the backups that run one at a time (`backup_turns`), the clients' and this.
- A good copy is one whose archive and manifest are both stored. Then its time is noted in the state
  folder, so it outlasts a restart, and the copies older than `DAYS_KEPT` are deleted, each named in
  a log line first (rule 25).
- `look` is what the landlord's health says of it: failed once the last good copy is older than
  `MOST_AGE`, or when there's none and the last try failed. It's None with no `[landlord]` table,
  which the log says once: there's no backup of the state then, and nothing stops for it.
"""

import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result
from sds.identity_and_secrets.landlord_backup import object_key
from sds.identity_and_secrets.landlord_replies import zoned_time
from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.backup_settings import (
    MOST_DUMP_BYTES,
    RECORD_RETENTION_DAYS,
    Backups,
    LandlordsBucket,
    read_landlords_bucket,
    read_storage_credential,
)
from sds.landlord.backup_turns import ANOTHER_RUNS, a_turn, delete_old
from sds.landlord.dumps import dump_file
from sds.landlord.launches import Launches
from sds.landlord.logs import log
from sds.landlord.record_manifest import manifest_key
from sds.landlord.replace_file import replace_file
from sds.landlord.schedule import why
from sds.landlord.state_archive import (
    STATE_COPY,
    StateManifest,
    is_inside,
    manifest_from,
    write_archive,
)
from sds.landlord.state_files import COPIED, StateFailed, StateFiles

CHECK: Final = "the copy of the landlord's state"
WHOSE: Final = "the landlord's R2 credential"
# The hour a night's copy is due, UTC, and how often a pass looks whether it is: oftener than the
# server kit's wait for the landlord to be ready, so a first copy is made within that.
NIGHT: Final = 1
COPY_EVERY_S: Final = 240.0
# A day, and three hours for a copy that waits for clients' backups or is tried again.
MOST_AGE: Final = timedelta(days=1, hours=3)
# As long as a client's record is kept.
DAYS_KEPT: Final = RECORD_RETENTION_DAYS
AT: Final = "at"


class StateCopies:
    def __init__(self, files: StateFiles, backups: Backups, launches: Launches) -> None:
        self.files = files
        self._backups = backups
        self._launches = launches
        self._note = files.state / COPIED
        self._failed = ""
        self._said_none = False

    def copy_when_due(self) -> None:
        """Makes the night's copy unless there's a good one. It raises what stopped it, which the
        schedule logs."""
        try:
            own = self._bucket()
            if own is not None and self._is_due():
                self._copy(own)
        except Exception as error:
            # Not swallowed: it's raised again, and kept for the health answer.
            self._failed = "; ".join(why(error).values())
            raise
        self._failed = ""
        if own is None and not self._said_none:
            log("the landlord's state has no backup", reason="the buckets file has no [landlord]")
        self._said_none = own is None

    def look(self) -> Result | None:
        """What was found of the last good copy, or None when the state has no backup set."""
        try:
            if self._bucket() is None:
                return None
        except Exception as error:
            # Not swallowed: a table that can't be read is one that's set, so the last good copy's
            # age still answers, and the reason is logged.
            log("the landlord's bucket can't be read", **why(error))
            unreadable = "; ".join(why(error).values())
        else:
            unreadable = ""
        try:
            last = self._last()
        except StateFailed as error:
            # Not swallowed: couldn't check, with its reason.
            return Result(CHECK, Answer.COULDNT_CHECK, f"{CHECK}: {error}")
        if last is None:
            if reason := self._failed or unreadable:
                return Result(CHECK, Answer.FAILED, f"{CHECK}: there's no good one: {reason}")
            reason = f"{CHECK}: the first one isn't made yet"
            return Result(CHECK, Answer.COULDNT_CHECK, reason)
        age = self._launches.now() - last
        if age > MOST_AGE:
            hours = int(MOST_AGE.total_seconds() // 3600)
            reason = (
                f"{CHECK}: the last good one is from {last.isoformat()}, over {hours} hours ago"
            )
            return Result(CHECK, Answer.FAILED, reason)
        if age < timedelta():
            reason = f"{CHECK}: the last good one's time, {last.isoformat()}, is still to come"
            return Result(CHECK, Answer.COULDNT_CHECK, reason)
        return Result(CHECK, Answer.PASSED)

    def _bucket(self) -> LandlordsBucket | None:
        return read_landlords_bucket(self._backups.settings.buckets)

    def _is_due(self) -> bool:
        now = self._launches.now().astimezone(UTC)
        night = now.replace(hour=NIGHT, minute=0, second=0, microsecond=0)
        if night > now:
            night -= timedelta(days=1)
        try:
            last = self._last()
        except StateFailed as error:
            # Not swallowed: it's logged, and a new copy writes the note again.
            log("the landlord's state is copied again", **why(error))
            return True
        return last is None or not night <= last <= now

    def _last(self) -> datetime | None:
        """When the last good copy was made, or None when none was."""
        try:
            given = object_from(self._note.read_bytes())
        except FileNotFoundError:
            # Not swallowed: no note is no good copy yet, which None says.
            return None
        except OSError as error:
            raise StateFailed(f"its note can't be read: {type(error).__name__}") from None
        last = zoned_time((given or {}).get(AT))
        if last is None:
            raise StateFailed("its note doesn't give a time")
        return last

    def _copy(self, own: LandlordsBucket) -> None:
        storage, bucket = self._backups.storage, own.bucket
        credential = read_storage_credential(bucket, WHOSE)
        if isinstance(credential, str):
            raise StateFailed(credential)
        with a_turn(self._launches) as mine:
            if not mine:
                raise StateFailed(ANOTHER_RUNS)
            began = self._launches.now().replace(microsecond=0)
            key = object_key(STATE_COPY, began, secrets.token_hex(8))
            left_out: list[str] = []
            with dump_file(self._backups.dumps) as file:
                manifest = write_archive(file, self.files.each(own.credentials, left_out))
                if left_out:
                    log("left out of the state's copy", files=left_out)
                _check_restorable(manifest)
                storage.put(bucket.name, credential, key, FileBody(file, manifest.size))
            storage.put(bucket.name, credential, manifest_key(key), manifest.as_json())
            _write_note(self._note, began)
        log(
            "the landlord's state is copied", key=key, size=manifest.size, files=len(manifest.files)
        )
        delete_old(storage, bucket, credential, None, STATE_COPY, began - timedelta(days=DAYS_KEPT))


def _check_restorable(manifest: StateManifest) -> None:
    """That a restore would take it, before it's called a good copy."""
    if manifest.size > MOST_DUMP_BYTES or manifest_from(manifest.as_json()) != manifest:
        raise StateFailed("the state is too large to copy")
    if not all(is_inside(each.path) for each in manifest.files):
        raise StateFailed("a file of the state has a name that a restore refuses")


def _write_note(path: Path, at: datetime) -> None:
    try:
        replace_file(path, json.dumps({AT: at.isoformat()}).encode())
    except OSError as error:
        raise StateFailed(f"its note can't be written: {type(error).__name__}") from None
