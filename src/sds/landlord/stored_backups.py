"""Reading one stored backup back from its client's own bucket: its manifest, and then its dump,
checked against it. A record's restore (`restore`) and a takeover's proof (`backup_proof`) each read
one so."""

from dataclasses import dataclass
from typing import IO

from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.backup_settings import (
    Backups,
    Bucket,
    read_buckets,
    read_storage_credential,
)
from sds.landlord.backups import NO_BUCKET
from sds.landlord.record_manifest import (
    MOST_COUNTED_MANIFEST,
    MOST_MANIFEST,
    Manifest,
    manifest_from,
    manifest_key,
)
from sds.landlord.vendors import Storage, StorageCredential, VendorFailed


class NotReadable(VendorFailed):
    """The backup can't be read back. The message is the reason, which holds no secret."""


@dataclass(frozen=True)
class StoredBackup:
    """The backup under `key` in a client's bucket."""

    storage: Storage
    bucket: Bucket
    credential: StorageCredential
    key: str

    def manifest(self, *, counted: bool = False) -> Manifest:
        """Its manifest, a record's unless it's `counted`; `VendorFailed` when it can't be read."""
        named = manifest_key(self.key)
        most = MOST_COUNTED_MANIFEST if counted else MOST_MANIFEST
        stored = self.storage.get(self.bucket.name, self.credential, named, most)
        manifest = manifest_from(stored, counted=counted)
        if manifest is None:
            raise NotReadable("the backup's manifest isn't one")
        return manifest

    def download(self, manifest: Manifest, file: IO[bytes]) -> bool:
        """Writes the dump into `file`, and gives whether it's the one `manifest` names."""
        self.storage.get_into(self.bucket.name, self.credential, self.key, manifest.size, file)
        return FileBody(file, manifest.size).sha256().hex() == manifest.sha256


def stored_backup(backups: Backups, client: str, key: str) -> StoredBackup:
    """The backup under `key` in `client`'s bucket, not read yet. `NotReadable` when the client has
    no bucket or its credential can't be read, and `ListError` for a buckets file that can't be."""
    bucket = read_buckets(backups.settings.buckets).get(client)
    if bucket is None:
        raise NotReadable(NO_BUCKET)
    credential = read_storage_credential(bucket)
    if isinstance(credential, str):
        raise NotReadable(credential)
    return StoredBackup(backups.storage, bucket, credential, key)
