"""The manifest beside each backup of a record, and of a database a takeover would take: what a
restore checks itself against.

It's one JSON object, stored next to the dump, `{"size", "sha256", "tables"}`: the dump's size in
bytes and SHA-256, and what the database held at the dump's own moment, for each of its tables by
name, `{"rows", "newest"}`: how many rows, and the newest one's key and time `at`, or null where a
table has no such row, and for every table of a takeover's. It holds no entry's content.
`postgres_commands` asks the database for the tables.

It's read back from outside, so it's checked before it's used (rule 30).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final, TypeGuard

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_backup import KEY_SUFFIX, SHA256_HEX, SHA256_KEY, SIZE_KEY
from sds.landlord.backup_settings import MOST_DUMP_BYTES
from sds.record.table import ENTRIES

MANIFEST_SUFFIX: Final = ".manifest.json"
# The most bytes a manifest, or a database's line for one, may be.
MOST_MANIFEST: Final = 64 * 1024
# The same for a counted database, which can have thousands of tables: its line, and its manifest,
# where a letter outside ASCII takes up to three times the bytes.
MOST_COUNTED_LINE: Final = 4 * 1024 * 1024
MOST_COUNTED_MANIFEST: Final = 4 * MOST_COUNTED_LINE
TABLES: Final = "tables"
ROWS: Final = "rows"
NEWEST: Final = "newest"
AT: Final = "at"

type Tables = Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class Manifest:
    size: int
    sha256: str
    tables: Tables

    def as_json(self) -> bytes:
        given = {SIZE_KEY: self.size, SHA256_KEY: self.sha256, TABLES: self.tables}
        return json.dumps(given).encode()


def manifest_key(dump_key: str) -> str:
    """The key of the manifest of the dump under `dump_key`."""
    return dump_key.removesuffix(KEY_SUFFIX) + MANIFEST_SUFFIX


def dump_key_of(key: str) -> str:
    """The key of the dump that `key`, a dump's or its manifest's, belongs to."""
    if key.endswith(MANIFEST_SUFFIX):
        return key.removesuffix(MANIFEST_SUFFIX) + KEY_SUFFIX
    return key


def manifest_from(given: bytes, *, counted: bool = False) -> Manifest | None:
    """The manifest `given` holds, a record's unless it's `counted`, a takeover's; or None when it
    isn't one."""
    read = object_from(given) or {}
    size, sha256, tables = read.get(SIZE_KEY), read.get(SHA256_KEY), read.get(TABLES)
    if set(read) != {SIZE_KEY, SHA256_KEY, TABLES} or not are_tables(tables):
        return None
    if not counted and not are_a_records(tables):
        return None
    if type(size) is not int or not 1 <= size <= MOST_DUMP_BYTES:
        return None
    if not isinstance(sha256, str) or SHA256_HEX.fullmatch(sha256) is None:
        return None
    return Manifest(size, sha256, tables)


def tables_from(line: bytes) -> Tables | None:
    """The tables that a database's line gives, or None when they aren't a record's."""
    tables = object_from(line)
    return tables if are_a_records(tables) else None


def rows_from(line: bytes) -> Tables | None:
    """The tables that a counted database's line gives, none of them for an empty one, or None when
    it isn't such a line."""
    tables = object_from(line)
    return tables if are_tables(tables) else None


def are_tables(tables: object) -> TypeGuard[Tables]:
    return isinstance(tables, dict) and all(_is_a_table(each) for each in tables.values())


def are_a_records(tables: object) -> TypeGuard[Tables]:
    """Whether `tables` says what each of a record's tables holds, its entries' among them."""
    return are_tables(tables) and ENTRIES.fullname in tables


def _is_a_table(given: object) -> bool:
    if not isinstance(given, dict) or set(given) != {ROWS, NEWEST}:
        return False
    rows, newest = given[ROWS], given[NEWEST]
    if type(rows) is not int or rows < 0:
        return False
    return newest is None or (
        isinstance(newest, dict)
        and AT in newest
        and all(type(value) in (str, int) for value in newest.values())
    )


def differences(backed_up: Tables, restored: Tables) -> tuple[str, ...]:
    """What `restored` holds otherwise than `backed_up`, by table, in counts alone."""
    found = []
    for name in sorted({*backed_up, *restored}):
        before, after = backed_up.get(name), restored.get(name)
        if before is None or after is None:
            found.append(f"{name} is in {'what was restored' if after else 'the backup'} alone")
        elif before[ROWS] != after[ROWS]:
            found.append(f"{name} has {after[ROWS]} rows, not {before[ROWS]}")
        elif before[NEWEST] != after[NEWEST]:
            found.append(f"{name}'s newest row is another one")
    return tuple(found)
