"""Issues one client's landlord credential (D-126), and rotates it alone (rule 12): a new value,
written to the file it's given for the owner alone (mode 0600), and its SHA-256 stored in the
hashes file in place of the client's old one, if any. Every other client's hash is untouched.

    python -m sds.landlord.issue_credential --hashes <file> --client <name> --to <file>

It holds a lock on `<hashes>.lock` while it reads and replaces the hashes, so two runs at once
never lose one's hash. It never writes over a file already at `--to`, and it prints nothing
secret: neither the value nor its hash, which go only to their files. The value reaches the
instance when the landlord places it there (D-168), which isn't this tool's work.
"""

import argparse
import fcntl
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.landlord.credentials import HashesError, hash_of, new_credential, read_hashes, write_hashes

WRITTEN_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


def main(arguments: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m sds.landlord.issue_credential")
    parser.add_argument("--hashes", type=Path, required=True)
    parser.add_argument("--client", required=True)
    parser.add_argument("--to", type=Path, required=True)
    given = parser.parse_args(arguments)
    if RESOURCE_NAME.fullmatch(given.client) is None:
        return _refused("the client's name isn't a lowercase DNS label")
    try:
        lock = open(f"{given.hashes}.lock", "a")
    except OSError as error:
        return _refused(f"the hashes' lock can't be opened: {type(error).__name__}")
    with lock:
        # Held across the read and the replace, so two runs at once never lose one's hash.
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _issued(given)


def _issued(given: argparse.Namespace) -> int:
    try:
        hashes = read_hashes(given.hashes) if given.hashes.exists() else {}
    except HashesError as error:
        return _refused(str(error))
    credential = new_credential()
    try:
        descriptor = os.open(given.to, WRITTEN_FLAGS, 0o600)
    except OSError as error:
        return _refused(f"the credential's file can't be made: {type(error).__name__}")
    with os.fdopen(descriptor, "w") as file:
        file.write(credential.reveal())
    try:
        write_hashes(given.hashes, hashes | {given.client: hash_of(credential.reveal())})
    except OSError as error:
        # Not swallowed: a credential whose hash isn't stored is good nowhere, so its file goes
        # and the tool refuses, naming the error's type alone.
        given.to.unlink()
        return _refused(f"the hash can't be stored: {type(error).__name__}")
    print(f"a new credential for {given.client} is written, and its hash is stored")
    return 0


def _refused(reason: str) -> int:
    print(f"refused: {reason}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
