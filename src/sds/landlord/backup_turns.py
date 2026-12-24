"""What every backup shares, a client's (`backups`) and the landlord's own state's (`state_copy`):
one runs at a time in the landlord's own process, and the old ones are deleted once a new one is
stored. A takeover's proof (`backup_proof`) backs up in a process of its own, so nothing there waits
for these: a person runs it when the nightly backups don't."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Final

from sds.identity_and_secrets.landlord_backup import key_time
from sds.landlord.backup_settings import Bucket
from sds.landlord.launches import Launches
from sds.landlord.logs import log
from sds.landlord.record_manifest import dump_key_of
from sds.landlord.vendors import Storage, StorageCredential, VendorFailed

ANOTHER_RUNS: Final = "another backup is running; ask again"
LOCK: Final = "backups"
# How long a backup waits for the one before it. The caller waits for this too (`BACKUP_TIMEOUT`).
WAIT_SECONDS: Final = 120.0


@contextmanager
def a_turn(launches: Launches) -> Iterator[bool]:
    """Holds the one lock on every backup, and gives whether it's held."""
    lock = launches.lock(LOCK)
    held = lock.acquire(timeout=WAIT_SECONDS)
    try:
        yield held
    finally:
        if held:
            lock.release()


def delete_old(
    storage: Storage,
    bucket: Bucket,
    credential: StorageCredential,
    client: str | None,
    resource: str,
    before: datetime,
) -> None:
    """Deletes each backup of `resource` in `bucket` begun before `before`, its dump and any
    manifest, naming each in a log line before it's deleted (rule 25). `client` is None for the
    landlord's own state."""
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
