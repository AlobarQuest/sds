"""Backing up a database: a client's ask for one of its own, a member's or its record (D-171). The
ask's body is checked against its contract before use (rule 30), the instance's caller's contract
being the authority (`landlord_backup`).

- The database is picked from the asking client's own list (`created`), on the landlord's own
  knowledge alone (rule 18): another client's database, a name on no list, or any name for a client
  the list no longer gives is the one refusal, and nothing is dumped. The client's record is asked
  for by the landlord's name for it, and its database's name there is the list's, never the ask's.
- Asked again with an ask id whose backup was stored, it gives the first reply and dumps nothing
  (rule 21); an ask id stored for another database is `400`. One backup runs at a time across every
  client, so their dumps never share the server's memory, processor, and disk; one that can't start
  within `WAIT_SECONDS` is couldn't check, with nothing done. So one ask id asked twice at once
  dumps once. A backup that failed recorded no reply, so asking again tries it whole again: one that
  failed after its upload, at its manifest or the record, leaves what it stored, which retention
  deletes in its time.
- A database whose engine, as the hosting gives it, isn't Postgres is refused, `not_postgres`.
- What's dumped is a `Source` (`dumps`): a member's database, or a client's record. A dump past the
  cap on its size is refused, `too_large`.
- The upload: from the dump's file, a piece at a time, into the client's own bucket with the
  client's own credential (`backup_settings`), under `object_key`; then, for a record, its manifest
  beside it (`record_manifest`). Once they're stored, the reply is recorded (`journal`), then given.
- Retention: then each of that database's backups older than the retention for its kind is deleted,
  a record's manifests too, each named in a log line before it's deleted (rule 25). A key that isn't
  one of its backups is never deleted. A list or a delete that fails doesn't fail the backup: it's
  logged, and the next backup tries again.

A body not of its contract is `400`. A list, a buckets file, a record, a vendor, or the landlord's
own folder that fails is `503`, with its reason logged; no reason holds a credential or the dump.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Final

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
from sds.landlord.clients import NOBODYS, Client, ListError
from sds.landlord.dumps import DumpFailed, Source, dump_file, dump_into
from sds.landlord.journal import JournalError
from sds.landlord.launches import Launches
from sds.landlord.logs import log
from sds.landlord.record_manifest import Manifest, dump_key_of, manifest_key
from sds.landlord.vendors import PastCap, Storage, StorageCredential, VendorFailed

# Coolify's `database_type` for a Postgres database.
POSTGRES: Final = "standalone-postgresql"
NO_BACKUPS: Final = "the landlord has no backups set"
NO_BUCKET: Final = "the buckets file gives the client no bucket"
ANOTHER_RUNS: Final = "another backup is running; ask again"
LOCK: Final = "backups"
# How long a backup waits for the one before it. The caller waits for this too (`BACKUP_TIMEOUT`).
WAIT_SECONDS: Final = 120.0


def answer_backup_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask to back up a database, with `body`."""
    given = object_from(body) or {}
    resource, ask_id = given.get(RESOURCE), given.get(ASK_ID_KEY)
    if set(given) != BACKUP_KEYS or not is_a_name(resource):
        return Answer(MALFORMED)
    if not is_a_name(ask_id):
        return Answer(MALFORMED, resource=resource)
    try:
        listed = landlord.clients.read().get(client, NOBODYS)
    except (ListError, JournalError) as error:
        # Not swallowed: couldn't check is answered 503, and its reason goes to the log line.
        return couldnt_check(resource, str(error))
    source = _source(client, listed, resource)
    return refused(resource) if source is None else back_up(landlord, source, ask_id)


def _source(client: str, listed: Client, resource: str) -> Source | None:
    """What `resource` names on `client`'s own list, `listed`: its record, or a database of its
    members'; None for neither."""
    if (record := listed.record) is not None and record.name == resource:
        return Source(client, resource, record.uuid, record=record.database)
    database = listed.databases.get(resource)
    return None if database is None else Source(client, resource, database)


def back_up(landlord: Landlord, source: Source, ask_id: str) -> Answer:
    """Backs up `source` once for `ask_id`, when no other backup is running."""
    resource = source.resource
    if landlord.backups is None:
        return couldnt_check(resource, NO_BACKUPS)
    try:
        before = _stored(landlord.launches, source, ask_id)
        if before is not None:
            return before
        return _back_up(landlord, landlord.backups, source, ask_id)
    except (ListError, JournalError, VendorFailed, DumpFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret
        # and never the dump, goes to the log line.
        return couldnt_check(resource, str(error))


@contextmanager
def _turn(launches: Launches) -> Iterator[bool]:
    """Holds the one lock on every backup, and gives whether it's held."""
    lock = launches.lock(LOCK)
    held = lock.acquire(timeout=WAIT_SECONDS)
    try:
        yield held
    finally:
        if held:
            lock.release()


def _stored(launches: Launches, source: Source, ask_id: str) -> Answer | None:
    """The first reply to `ask_id`, when its backup was stored."""
    stored = launches.journal.read_backup(source.client, ask_id)
    if stored is None:
        return None
    if stored[RESOURCE] != source.resource:
        return Answer(MALFORMED, resource=source.resource)
    return Answer(BACKED_UP_STATUS, stored, source.resource)


def _back_up(landlord: Landlord, backups: Backups, source: Source, ask_id: str) -> Answer:
    resource, launches = source.resource, landlord.launches
    if landlord.hosting.database_engine(source.container) != POSTGRES:
        return _refused(resource, Refusal.NOT_POSTGRES)
    bucket = read_buckets(backups.settings.buckets).get(source.client)
    if bucket is None:
        return couldnt_check(resource, NO_BUCKET)
    credential = read_storage_credential(bucket)
    if isinstance(credential, str):
        return couldnt_check(resource, credential)
    with _turn(launches) as mine:
        if not mine:
            return couldnt_check(resource, ANOTHER_RUNS)
        # Again, since the backup it waited for may have been this one.
        before = _stored(launches, source, ask_id)
        if before is not None:
            return before
        began = launches.now().replace(microsecond=0)
        try:
            reply = _store(launches, backups, source, ask_id, began, bucket, credential)
        except PastCap:
            return _refused(resource, Refusal.TOO_LARGE)
    # After its turn, so that a slow list or delete keeps no other client's backup waiting.
    past = began - timedelta(days=source.days_kept(backups.settings))
    delete_old(backups.storage, bucket, credential, source.client, resource, past)
    return Answer(BACKED_UP_STATUS, reply, resource)


def _store(
    launches: Launches,
    backups: Backups,
    source: Source,
    ask_id: str,
    began: datetime,
    bucket: Bucket,
    credential: StorageCredential,
) -> dict[str, Any]:
    """Dumps `source`, stores its dump and any manifest, and records and gives the reply."""
    key = object_key(source.resource, began, ask_id)
    with dump_file(backups.dumps) as file:
        dump = dump_into(file, launches.docker, backups.settings, source)
        backups.storage.put(bucket.name, credential, key, dump.body)
    if dump.tables is not None:
        manifest = Manifest(dump.body.size, dump.sha256, dump.tables)
        backups.storage.put(bucket.name, credential, manifest_key(key), manifest.as_json())
    reply: dict[str, Any] = {
        RESOURCE: source.resource,
        ASK_ID_KEY: ask_id,
        TIME_KEY: began.isoformat(),
        SIZE_KEY: dump.body.size,
        SHA256_KEY: dump.sha256,
        KEY_KEY: key,
    }
    launches.journal.write_backup(source.client, ask_id, reply)
    return reply


def _refused(resource: str, refusal: Refusal) -> Answer:
    return Answer(REFUSED_STATUS, {REFUSED_KEY: refusal.value}, resource)


def delete_old(
    storage: Storage,
    bucket: Bucket,
    credential: StorageCredential,
    client: str,
    resource: str,
    before: datetime,
) -> None:
    """Deletes each backup of `resource` in `bucket` begun before `before`, its dump and any
    manifest, naming each in a log line before it's deleted (rule 25)."""
    try:
        for key in storage.keys(bucket.name, credential, f"{resource}/"):
            began = key_time(resource, dump_key_of(key))
            if began is not None and began < before:
                log("deleting an old backup", client=client, resource=resource, key=key)
                storage.delete(bucket.name, credential, key)
    except VendorFailed as error:
        # Not swallowed: the backup is stored and stands; the old ones are left to the next
        # backup, and the reason, which holds no secret, is logged.
        log("old backups not deleted", client=client, resource=resource, reason=str(error))
