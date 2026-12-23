"""Puts one copy of the landlord's own state (`state_copy`) back, into an empty folder. A person
runs it with the landlord stopped, in a container of the landlord's image with its volumes
(`docs/operations/restore.md`):

    python -m sds.landlord.restore_state --host <R2 host> --bucket <name> \\
        --credential <file> --backup <key> --into <folder>

It takes each from the command, never from the landlord's settings: the buckets file that names the
bucket is among what was lost. It has no address, so no instance can restore anything.

1. It refuses a folder that isn't empty, or that's a symlink.
2. It reads the copy's manifest, and refuses one that names a path outside the folder.
3. It says what it will restore, and where, in one log line (rule 25).
4. It downloads the archive to a file with no name, and checks its size and SHA-256.
5. It writes every file into a folder of its own there, checking each one's path, size, and SHA-256.
6. Only once all are good and on disk does it put them in place, by renames, the credentials' hashes
   last: without them the landlord answers no ask. Whatever stops it, it takes away what it wrote.
   If it's killed before it can, the folder isn't empty, so another run refuses it.

Its last log line gives the answer, the copy's time, and a reason unless it passed: passed, exit 0;
failed, exit 1, when the folder isn't empty or the copy isn't what its manifest names; or couldn't
check, exit 3. No line holds a credential or a file's content (rule 23).
"""

import argparse
import os
import secrets
import shutil
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final, NoReturn

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.landlord_backup import key_time
from sds.identity_and_secrets.outbound import HOST, Outbound
from sds.landlord.backup_settings import BUCKET, Bucket, read_storage_credential
from sds.landlord.logs import log
from sds.landlord.r2 import R2
from sds.landlord.record_manifest import manifest_key
from sds.landlord.replace_file import flush_folder
from sds.landlord.state_archive import (
    MOST_MANIFEST,
    STATE_COPY,
    NotTheCopy,
    StateManifest,
    files_of,
    is_inside,
    manifest_from,
)
from sds.landlord.state_copy import WHOSE
from sds.landlord.vendors import Storage, StorageCredential, VendorFailed

CHECK: Final = "the restore of the landlord's state"
NOTHING: Final = "nothing is put in place"
EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


class _BadArguments(Exception):
    """What was asked isn't of its shape. The message says what, and no value."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _BadArguments(message)


def main(arguments: Sequence[str]) -> int:
    copied_at = None
    try:
        given = _parsed(arguments)
        copied_at = key_time(STATE_COPY, given.backup)
        credential = read_storage_credential(Bucket(given.bucket, given.credential), WHOSE)
        if isinstance(credential, str):
            raise _BadArguments(credential)
        outbound = Outbound(https_sender(), sleep=time.sleep)
        storage = R2(given.host, outbound, now=lambda: datetime.now(UTC))
        result = restore_state(storage, given.bucket, credential, given.backup, given.into)
    except _BadArguments as error:
        # Not swallowed: said as couldn't check.
        result = Result(CHECK, Answer.COULDNT_CHECK, str(error))
    log(
        "restore of the landlord's state ended",
        answer=result.answer.value,
        reason=result.reason,
        copied_at=None if copied_at is None else copied_at.isoformat(),
    )
    return EXIT_CODES[result.answer]


def _parsed(arguments: Sequence[str]) -> argparse.Namespace:
    parser = _Parser(
        prog="python -m sds.landlord.restore_state", description="Restore the landlord's own state"
    )
    parser.add_argument("--host", required=True, help="R2's S3 host for the account")
    parser.add_argument("--bucket", required=True, help="the landlord's own bucket")
    parser.add_argument("--credential", required=True, type=Path, help="its credential's file")
    parser.add_argument("--backup", required=True, help="the copy's key, which ends in .dump")
    parser.add_argument("--into", required=True, type=Path, help="the empty state folder")
    given = parser.parse_args(arguments)
    if HOST.fullmatch(given.host) is None or BUCKET.fullmatch(given.bucket) is None:
        raise _BadArguments("the host or the bucket isn't of its shape")
    if key_time(STATE_COPY, given.backup) is None:
        raise _BadArguments("the backup isn't the key of a copy of the landlord's state")
    if not given.credential.is_absolute() or not given.into.is_absolute():
        raise _BadArguments("the credential and the folder are each an absolute path")
    return given


def restore_state(
    storage: Storage, bucket: str, credential: StorageCredential, key: str, into: Path
) -> Result:
    """Restores the copy under `key` into `into`, whole or not at all."""
    try:
        if not _is_empty(into):
            reason = f"the folder isn't empty, or is a symlink; {NOTHING}"
            return Result(CHECK, Answer.FAILED, reason)
        manifest = manifest_from(storage.get(bucket, credential, manifest_key(key), MOST_MANIFEST))
        if manifest is None:
            return Result(CHECK, Answer.COULDNT_CHECK, "the copy's manifest isn't one")
        if not all(is_inside(each.path) for each in manifest.files):
            reason = f"the manifest names a path outside the folder; {NOTHING}"
            return Result(CHECK, Answer.FAILED, reason)
        _say(key, manifest, into)
        with tempfile.TemporaryFile(dir=into) as file:
            storage.get_into(bucket, credential, key, manifest.size, file)
            _put_back(file, manifest, into)
    except NotTheCopy as error:
        # Not swallowed: the copy is refused, with the reason.
        return Result(CHECK, Answer.FAILED, f"{error}; {NOTHING}")
    except VendorFailed as error:
        # Not swallowed: couldn't check, with its reason, which holds no secret.
        return Result(CHECK, Answer.COULDNT_CHECK, str(error))
    except OSError as error:
        # Not swallowed: couldn't check, by its type alone, since its text holds a path.
        reason = f"the folder can't be read or written: {type(error).__name__}"
        return Result(CHECK, Answer.COULDNT_CHECK, reason)
    return Result(CHECK, Answer.PASSED)


def _is_empty(folder: Path) -> bool:
    return not folder.is_symlink() and not os.listdir(folder)


def _say(key: str, manifest: StateManifest, into: Path) -> None:
    """What will be restored: how many files for each folder, and the copy's time."""
    copied_at = key_time(STATE_COPY, key)
    log(
        "restoring the landlord's state",
        backup=key,
        copied_at=None if copied_at is None else copied_at.isoformat(),
        size=manifest.size,
        files=Counter(each.path.rpartition("/")[0] or "." for each in manifest.files),
        into=str(into),
    )


def _put_back(file: IO[bytes], manifest: StateManifest, into: Path) -> None:
    """Writes the archive's files apart, and puts them in place once every one is good."""
    apart = into / f".restoring-{secrets.token_hex(8)}"
    placed: list[Path] = []
    try:
        apart.mkdir(mode=0o700)
        for path, content in files_of(file, manifest):
            _write(apart / path, content, apart)
        for folder, _, _ in os.walk(apart):
            flush_folder(Path(folder))
        # Again, since the download can take long enough for something to be put there.
        if os.listdir(into) != [apart.name]:
            raise NotTheCopy("something else was put in the folder meanwhile")
        for name in dict.fromkeys(each.path.partition("/")[0] for each in manifest.files):
            os.rename(apart / name, into / name)
            placed.append(into / name)
        apart.rmdir()
        flush_folder(into)
    except BaseException:
        for each in (*placed, apart):
            _remove(each)
        raise


def _write(path: Path, content: bytes, apart: Path) -> None:
    """Writes one file on disk, for the landlord's user alone, in folders made as they're needed."""
    for folder in reversed(path.relative_to(apart).parents[:-1]):
        (apart / folder).mkdir(mode=0o700, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as written:
        written.write(content)
        written.flush()
        os.fsync(written.fileno())


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
