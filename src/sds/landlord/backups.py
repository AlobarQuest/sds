"""The ask to back up one of the client's databases (D-171). Its body is checked against its
contract before use (rule 30), the instance's caller's contract being the authority
(`landlord_backup`).

- The database is picked from the asking client's own list (`created`), on the landlord's own
  knowledge alone (rule 18): another client's database, a name on no list, or any name for a
  client the list no longer gives is the one refusal, and nothing is dumped.
- Asked again with an ask id whose backup was stored, it gives the first reply and dumps nothing
  (rule 21); an ask id stored for another database is `400`. One client's backups take turns, so
  one ask id asked twice at once dumps once. A backup that failed recorded no reply, so asking
  again tries it whole again: one that failed after its upload, at the record, leaves that object,
  which retention deletes in its time.
- A database whose engine, as the hosting gives it, isn't Postgres is refused, `not_postgres`.
- The dump: `pg_dump` in its custom format, run in the database's container, which Coolify names by
  the database's uuid, as the database's own user over its local socket, which Coolify's Postgres
  trusts (Infra Brain lesson 551): no password is read or sent. `timeout` stops it in its
  container at the time limit, and the landlord stops reading at the limit too. The end of its
  standard error is read, capped, and a dump that fails gives a fixed reason for the failure it
  names (`FAILURES`): never its text, which can quote the database. Its output is
  written to the client's file in the landlord's own folder, for the landlord's user alone, up to
  the cap on a dump's size, where it's stopped and refused, `too_large`, and within the time
  limit. The file is read back and removed before the upload, whatever the answer.
- The upload: into the client's own bucket with the client's own credential (`backup_settings`),
  under `object_key`. Once it's stored, the reply is recorded (`journal`), then given.
- Retention: then each of that database's backups older than the retention is deleted, each named
  in a log line before it's deleted (rule 25). A key that isn't one of its backups is never
  deleted. A list or a delete that fails doesn't fail the backup: it's logged, and the next backup
  tries again.

A body not of its contract is `400`. A list, a buckets file, a record, a vendor, or the landlord's
own folder that fails is `503`, with its reason logged; no reason holds a credential or the dump.
"""

import hashlib
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_backup import (
    ASK_ID_KEY,
    BACKED_UP_STATUS,
    BACKUP_KEYS,
    KEY_KEY,
    SHA256_KEY,
    SIZE_KEY,
    TIME_KEY,
    key_time,
    object_key,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
)
from sds.landlord.answers import MALFORMED, Answer, couldnt_check, refused
from sds.landlord.asks import Landlord
from sds.landlord.backup_settings import (
    Backups,
    Bucket,
    read_buckets,
    read_storage_credential,
)
from sds.landlord.clients import NOBODYS, ListError
from sds.landlord.created import listed_clients
from sds.landlord.journal import JournalError
from sds.landlord.logs import log
from sds.landlord.vendors import Docker, PastCap, Storage, StorageCredential, VendorFailed

# Coolify's `database_type` for a Postgres database.
POSTGRES: Final = "standalone-postgresql"


def pg_dump_command(seconds: int) -> tuple[str, ...]:
    """`pg_dump` in its custom format, stopped in its container by `timeout` at `seconds`. Fixed
    text but the whole number: the shell reads the user and the database from the container's own
    environment."""
    return (
        "sh",
        "-c",
        f"exec timeout {int(seconds)} pg_dump --format=custom --no-password "
        '--username="$POSTGRES_USER" --dbname="$POSTGRES_DB"',
    )


# A failure pg_dump names in its standard error, by words it writes for it, and the fixed reason
# the landlord gives in its place.
FAILURES: Final = (
    ((b"connection to server", b"could not connect"), "it couldn't connect to the database"),
    ((b"permission denied",), "it was refused part of the database"),
    ((b"server version mismatch",), "its version doesn't match the database's"),
)
NO_BACKUPS: Final = "the landlord has no backups set"
NO_BUCKET: Final = "the buckets file gives the client no bucket"


class DumpFailed(Exception):
    """The dump gave nothing to store. The message is the reason, which never holds the dump."""


def answer_backup_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask to back up a database, with `body`."""
    given = object_from(body) or {}
    resource, ask_id = given.get(RESOURCE), given.get(ASK_ID_KEY)
    if set(given) != BACKUP_KEYS or not is_a_name(resource):
        return Answer(MALFORMED)
    if not is_a_name(ask_id):
        return Answer(MALFORMED, resource=resource)
    try:
        listed = listed_clients(landlord.clients, landlord.launches.journal).get(client, NOBODYS)
        database = listed.databases.get(resource)
        if database is None:
            return refused(resource)
        if landlord.backups is None:
            return couldnt_check(resource, NO_BACKUPS)
        with landlord.launches.lock(f"backups {client}"):
            return _back_up(landlord, landlord.backups, client, resource, database, ask_id)
    except (ListError, JournalError, VendorFailed, DumpFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret
        # and never the dump, goes to the log line.
        return couldnt_check(resource, str(error))


def _back_up(
    landlord: Landlord, backups: Backups, client: str, resource: str, database: str, ask_id: str
) -> Answer:
    journal = landlord.launches.journal
    stored = journal.read_backup(client, ask_id)
    if stored is not None:
        if stored[RESOURCE] != resource:
            return Answer(MALFORMED, resource=resource)
        return Answer(BACKED_UP_STATUS, stored, resource)
    if landlord.hosting.database_engine(database) != POSTGRES:
        return _refused(resource, Refusal.NOT_POSTGRES)
    bucket = read_buckets(backups.settings.buckets).get(client)
    if bucket is None:
        return couldnt_check(resource, NO_BUCKET)
    credential = read_storage_credential(bucket)
    if isinstance(credential, str):
        return couldnt_check(resource, credential)
    began = landlord.launches.now().replace(microsecond=0)
    try:
        dump = _dump(landlord.launches.docker, backups, client, database)
    except PastCap:
        return _refused(resource, Refusal.TOO_LARGE)
    key = object_key(resource, began, ask_id)
    backups.storage.put(bucket.name, credential, key, dump)
    reply: dict[str, object] = {
        RESOURCE: resource,
        ASK_ID_KEY: ask_id,
        TIME_KEY: began.isoformat(),
        SIZE_KEY: len(dump),
        SHA256_KEY: hashlib.sha256(dump).hexdigest(),
        KEY_KEY: key,
    }
    journal.write_backup(client, ask_id, reply)
    before = began - timedelta(days=backups.settings.retention_days)
    delete_old(backups.storage, bucket, credential, client, resource, before)
    return Answer(BACKED_UP_STATUS, reply, resource)


def _refused(resource: str, refusal: Refusal) -> Answer:
    return Answer(REFUSED_STATUS, {REFUSED_KEY: refusal.value}, resource)


def _dump(docker: Docker, backups: Backups, client: str, database: str) -> bytes:
    """The database's dump, written to the client's file in the landlord's folder and read back.
    The file is removed whatever happens."""
    path = backups.dumps / f"{client}.dump"
    settings = backups.settings
    try:
        backups.dumps.mkdir(mode=0o700, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
        with os.fdopen(os.open(path, flags, 0o600), "wb") as into:
            ran = docker.execute_into(
                database,
                pg_dump_command(settings.seconds),
                into,
                settings.seconds,
                settings.most_bytes,
            )
        dump = path.read_bytes()
    except OSError as error:
        raise DumpFailed(
            f"the dump's file can't be written or read: {type(error).__name__}"
        ) from None
    finally:
        _remove(path)
    if ran.exit_code != 0:
        raise DumpFailed(failed_reason(ran.exit_code, ran.output))
    if not dump:
        raise DumpFailed("pg_dump wrote nothing")
    return dump


def failed_reason(code: int, errors: bytes) -> str:
    """Why pg_dump failed, from its exit code and the first failure in `FAILURES` its standard
    error names, in fixed words alone."""
    for words, reason in FAILURES:
        if any(each in errors for each in words):
            return f"pg_dump exited {code}: {reason}"
    return f"pg_dump exited {code}"


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        # Not swallowed: the answer stands, and the file left behind is logged by its type alone.
        log("a dump's file can't be removed", error=type(error).__name__)


def delete_old(
    storage: Storage,
    bucket: Bucket,
    credential: StorageCredential,
    client: str,
    resource: str,
    before: datetime,
) -> None:
    """Deletes each backup of `resource` in `bucket` begun before `before`, naming each in a log
    line before it's deleted (rule 25)."""
    try:
        for key in storage.keys(bucket.name, credential, f"{resource}/"):
            began = key_time(resource, key)
            if began is not None and began < before:
                log("deleting an old backup", client=client, resource=resource, key=key)
                storage.delete(bucket.name, credential, key)
    except VendorFailed as error:
        # Not swallowed: the backup is stored and stands; the old ones are left to the next
        # backup, and the reason, which holds no secret, is logged.
        log("old backups not deleted", client=client, resource=resource, reason=str(error))
