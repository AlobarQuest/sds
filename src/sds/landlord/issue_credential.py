"""Issues one client's landlord credential (D-126), and rotates it alone (rule 12): a new value,
written to the file it's given for the owner alone (mode 0600), and its SHA-256 stored in the
hashes file in place of the client's old one, if any. Every other client's hash is untouched. When
it was made is kept beside the hashes (`credential_times`), which is what its age is read from.

    python -m sds.landlord.issue_credential --hashes <file> --client <name> --to <file>

It holds a lock on `<hashes>.lock` while it reads and replaces the hashes, so two runs at once
never lose one's hash. The time is kept before the hash, so no hash is stored with no time. Times
that can't be read hold back no new credential, which may be to replace an exposed one: they're
replaced, the tool says so, and each other client's age then couldn't check until it has a new
credential too. It never writes over a file already at `--to`, and it prints nothing
secret: neither the value nor its hash, which go only to their files. The value reaches the
instance when the landlord places it there (D-168), which isn't this tool's work.
"""

import argparse
import fcntl
import os
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.landlord.credential_times import TimesError, read_times, times_beside, write_times
from sds.landlord.credentials import HashesError, hash_of, new_credential, read_hashes, write_hashes

WRITTEN_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


def main(arguments: Sequence[str], now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> int:
    parser = argparse.ArgumentParser(prog="python -m sds.landlord.issue_credential")
    parser.add_argument("--hashes", type=Path, required=True)
    parser.add_argument("--client", required=True)
    parser.add_argument("--to", type=Path, required=True)
    given = parser.parse_args(arguments)
    if RESOURCE_NAME.fullmatch(given.client) is None:
        return _refused("the client's name isn't a lowercase DNS label")
    kept = (given.hashes, Path(f"{given.hashes}.lock"), times_beside(given.hashes))
    if given.to.resolve() in {each.resolve() for each in kept}:
        return _refused("the credential's file is one the landlord keeps its hashes or times in")
    try:
        lock = open(f"{given.hashes}.lock", "a")
    except OSError as error:
        return _refused(f"the hashes' lock can't be opened: {type(error).__name__}")
    with lock:
        # Held across the read and the replace, so two runs at once never lose one's hash.
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _issued(given, now())


def _issued(given: argparse.Namespace, at: datetime) -> int:
    try:
        hashes = read_hashes(given.hashes) if given.hashes.exists() else {}
    except HashesError as error:
        return _refused(str(error))
    beside = times_beside(given.hashes)
    try:
        times = read_times(beside)
    except TimesError as error:
        # Not swallowed: said here, and each other client's age couldn't check from now on.
        print(f"every other client's credential's age isn't known now: {error}", file=sys.stderr)
        times = {}
    credential = new_credential()
    hashed = hash_of(credential.reveal())
    try:
        descriptor = os.open(given.to, WRITTEN_FLAGS, 0o600)
    except OSError as error:
        return _refused(f"the credential's file can't be made: {type(error).__name__}")
    with os.fdopen(descriptor, "w") as file:
        file.write(credential.reveal())
    try:
        write_times(beside, times, hashes.values(), hashed, at)
        write_hashes(given.hashes, hashes | {given.client: hashed})
    except OSError as error:
        # Not swallowed: a credential whose hash isn't stored is good nowhere, so its file goes
        # and the tool refuses, naming the error's type alone.
        given.to.unlink()
        return _refused(f"the hash or its time can't be stored: {type(error).__name__}")
    print(f"a new credential for {given.client} is written, and its hash is stored")
    return 0


def _refused(reason: str) -> int:
    print(f"refused: {reason}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
