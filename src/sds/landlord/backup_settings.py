"""What a backup needs beside the client's list (D-171): the landlord's settings for backups, each
client's bucket, and each client's credential at its bucket.

- The settings (`BackupSettings`): the buckets file's path, the cap on one dump's size in bytes,
  the time limit on one dump in seconds, and the retention in days, a member's and a record's
  each its own. Each cap and limit is a setting no larger than the code's own most (rule 32); a
  record's retention has no setting yet, and is `RECORD_RETENTION_DAYS`.
- The buckets file, its own TOML file, read whole at each ask, as the client's list is, so a new
  client's bucket needs no restart: under `[clients.<client>]`, the client's `bucket`, an R2
  bucket's name, and `credential`, the absolute path of the client's R2 credential file. A bucket
  or a credential named for two clients makes the file unreadable, so one client's backups never
  reach another's bucket. A file it can't read whole raises `ListError`, naming what's wrong.
- The credential file: placed for the landlord's user alone (D-168's shape, `placed_file`), read
  at each ask, holding `<access key id>:<secret access key>` (`STORAGE_CREDENTIAL`).
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.placed_file import PlacedFile, read_placed
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import ListError
from sds.landlord.vendors import Storage, StorageCredential

# R2's bucket names: 3 to 63 lowercase letters, digits, and hyphens, a letter or digit at each end.
BUCKET: Final = re.compile(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]")
BUCKET_KEYS: Final = frozenset({"bucket", "credential"})
STORAGE_CREDENTIAL: Final = re.compile(r"[A-Za-z0-9]{16,128}:[A-Za-z0-9+/=_-]{16,128}")
# The code's own most for each setting. A dump is on the landlord's disk while it's uploaded.
MOST_DUMP_BYTES: Final = 1024**3
MOST_DUMP_SECONDS: Final = 3600
MOST_RETENTION_DAYS: Final = 3650
# Each setting's value when it's unset: 14 days of nightly dumps of a few small databases stays
# inside R2's free tier.
DEFAULT_DUMP_BYTES: Final = 256 * 1024**2
DEFAULT_DUMP_SECONDS: Final = 900
DEFAULT_RETENTION_DAYS: Final = 14
# How long a record's backups are kept (the Warden, 2026-12-23).
RECORD_RETENTION_DAYS: Final = 30


@dataclass(frozen=True)
class BackupSettings:
    buckets: Path
    most_bytes: int
    seconds: int
    retention_days: int
    record_retention_days: int = RECORD_RETENTION_DAYS


@dataclass(frozen=True)
class Backups:
    """What the backup ask is served from: the bucket store, the settings, and the landlord's own
    folder for a dump while it's uploaded or restored."""

    storage: Storage
    settings: BackupSettings
    dumps: Path


@dataclass(frozen=True)
class Bucket:
    name: str
    credential: Path


def read_buckets(path: Path) -> dict[str, Bucket]:
    """Each client's bucket, by the client's name."""
    try:
        listed = tomllib.loads(path.read_text())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ListError(f"the buckets file can't be read: {type(error).__name__}") from None
    if set(listed) != {"clients"} or not isinstance(listed["clients"], dict):
        raise ListError("the buckets file holds one table, clients, and nothing else")
    buckets = {}
    for client, given in listed["clients"].items():
        if not isinstance(client, str) or RESOURCE_NAME.fullmatch(client) is None:
            raise ListError("the buckets file names a client with what isn't a lowercase DNS label")
        buckets[client] = _bucket(given)
    if len({each.name for each in buckets.values()}) != len(buckets) or len(
        {each.credential for each in buckets.values()}
    ) != len(buckets):
        raise ListError("the buckets file gives one bucket or credential to two clients")
    return buckets


def _bucket(given: object) -> Bucket:
    if not isinstance(given, dict) or set(given) != BUCKET_KEYS:
        raise ListError("a client's bucket gives its bucket and its credential, and nothing else")
    name, credential = given["bucket"], given["credential"]
    if not isinstance(name, str) or BUCKET.fullmatch(name) is None:
        raise ListError("a bucket's name is 3 to 63 lowercase letters, digits, and hyphens")
    if not isinstance(credential, str) or not Path(credential).is_absolute():
        raise ListError("a client's credential is an absolute path")
    return Bucket(name, Path(credential))


def read_storage_credential(bucket: Bucket) -> StorageCredential | str:
    """The client's credential at `bucket`, or the reason it couldn't be read, which never holds
    it."""
    value = read_placed(
        PlacedFile(bucket.credential), "the client's R2 credential", STORAGE_CREDENTIAL
    )
    if isinstance(value, str):
        return value
    key_id, secret = value.reveal().split(":")
    return StorageCredential(key_id, SecretValue(secret))
