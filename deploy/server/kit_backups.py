"""Where the landlord puts the client's backups and the copies of its own state, from the settings
file's optional `[backups.client]` and `[backups.landlord]`: a bucket's name, and the Bitwarden IDs
of its R2 credential's two halves. The kit makes the landlord's buckets file from them, by the shape
`sds.landlord.backup_settings` reads, and places each credential as one file. With a bucket and no
IDs, a person places that credential: at the path the buckets file gives already, or else at the one
the kit would use."""

import json
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from sds.identity_and_secrets.uuids import UUID_HEX
from sds.instance.places import PLACED
from sds.landlord.backup_settings import (
    BUCKET,
    CLIENTS,
    LANDLORD,
    read_buckets,
    read_landlords_bucket,
)

CLIENT: Final = "client"
WHOSE: Final = (CLIENT, LANDLORD)
KEYS: Final = ("bucket", "access_key_id", "secret_access_key")
# The restore's steps use this path (`docs/operations/restore.md`).
LANDLORDS_CREDENTIAL: Final = "landlord-r2"


@dataclass(frozen=True)
class BackupPlace:
    """A bucket, and the Bitwarden IDs of its credential's two halves, both or neither."""

    bucket: str
    access_key_id: str | None = None
    secret_access_key: str | None = None


def credentials_file(whose: str, client: str) -> str:
    """The file's name under `/run/sds`. No client's name makes it the landlord's own."""
    return LANDLORDS_CREDENTIAL if whose == LANDLORD else f"r2-{client}"


def read_backups(given: object, problems: list[str]) -> dict[str, BackupPlace]:
    """Each place the settings file's `backups` gives. What's wrong is added to `problems`."""
    if given is None:
        return {}
    if not isinstance(given, dict):
        problems.append("backups: it isn't a table")
        return {}
    problems += [f"backups.{name}: nothing declares it" for name in given if name not in WHOSE]
    read = {name: _place(name, given[name], problems) for name in WHOSE if name in given}
    places = {name: place for name, place in read.items() if place is not None}
    if len({place.bucket for place in places.values()}) != len(places):
        problems.append("backups: the client and the landlord have the same bucket")
    return places


def _place(name: str, given: object, problems: list[str]) -> BackupPlace | None:
    if not isinstance(given, dict):
        problems.append(f"backups.{name}: it isn't a table")
        return None
    bucket, *ids = (given.get(key) for key in KEYS)
    bad = [f"backups.{name}.{key}: nothing declares it" for key in given if key not in KEYS]
    if not isinstance(bucket, str) or BUCKET.fullmatch(bucket) is None:
        bad.append(f"backups.{name}.bucket: it's missing or of the wrong shape")
    for key, value in zip(KEYS[1:], ids, strict=True):
        if value is not None and not (isinstance(value, str) and UUID_HEX.fullmatch(value)):
            bad.append(f"backups.{name}.{key}: it's of the wrong shape")
    if (ids[0] is None) is not (ids[1] is None):
        bad.append(f"backups.{name}: its two Bitwarden IDs are given together or not at all")
    problems += bad
    return None if bad else BackupPlace(str(bucket), *ids)


def buckets_file(held: bytes | None, places: Mapping[str, BackupPlace], client: str) -> str | None:
    """The buckets file with each of `places` in it and everything else `held` gives, or None when
    it's so already. Raises `ValueError` when `held` can't be read, and `ListError` when the
    landlord wouldn't read the new one."""
    listed: dict[str, Any] = tomllib.loads((held or b"").decode())
    of_clients = listed.get(CLIENTS, {})
    if not isinstance(of_clients, dict) or not all(
        isinstance(each, dict)
        for each in (*of_clients.values(), *(v for k, v in listed.items() if k != CLIENTS))
    ):
        raise ValueError("it isn't tables alone")
    wanted = {**listed, CLIENTS: dict(of_clients)}
    for whose, place in places.items():
        there = listed.get(LANDLORD) if whose == LANDLORD else wanted[CLIENTS].get(client)
        path = str(PLACED / credentials_file(whose, client))
        if place.access_key_id is None and isinstance(there, dict):
            # A person placed this one, where the file says.
            path = there.get("credential", path)
        table = {"bucket": place.bucket, "credential": path}
        if whose == LANDLORD:
            wanted[LANDLORD] = table
        else:
            wanted[CLIENTS][client] = table
    if not wanted[CLIENTS]:
        del wanted[CLIENTS]
    if wanted == listed:
        return None
    text = _text(wanted)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "buckets.toml"
        path.write_text(text)
        read_buckets(path)
        read_landlords_bucket(path)
    return text


def _text(tables: Mapping[str, Any]) -> str:
    # A client's name is a DNS label, which TOML takes as a key with no quotes.
    named = {f"{CLIENTS}.{name}": table for name, table in tables.get(CLIENTS, {}).items()}
    named |= {name: table for name, table in tables.items() if name != CLIENTS}
    return "\n".join(
        "".join(
            [f"[{name}]\n", *(f"{key} = {json.dumps(value)}\n" for key, value in table.items())]
        )
        for name, table in named.items()
    )
