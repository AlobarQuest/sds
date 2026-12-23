"""A landlord that copies its own state, as `tests.landlord.backups.conftest` makes one that backs
up its clients' databases. The test's own folder stands for the state volume: beside the landlord's
files it holds the clients' placed credentials, which a copy must leave out. Nothing is real."""

import io
import json
import tarfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from sds.checks.result import Answer
from sds.landlord.backup_settings import Bucket, read_storage_credential
from sds.landlord.restore_state import restore_state
from sds.landlord.state_copy import StateCopies
from sds.landlord.state_files import COPIED
from tests.landlord.backups.conftest import Backing, backing_landlord, made_up_r2_credential, place

BUCKET = "sds-landlords-own"


@dataclass
class Copying:
    """The running landlord, its state volume, and its own bucket."""

    backing: Backing
    folder: Path
    credential: str

    @property
    def running(self):
        return self.backing.running

    @property
    def storage(self):
        return self.backing.storage

    @property
    def clock(self):
        return self.running.launches.now

    @property
    def copies(self) -> StateCopies:
        return self.running.served.state_copies

    @property
    def buckets(self):
        return self.folder / "buckets.toml"

    @property
    def objects(self):
        return self.storage.buckets.setdefault(BUCKET, {})

    @property
    def archives(self):
        return sorted(key for key in self.objects if key.endswith(".dump"))

    def restart(self):
        """What a landlord started again on the same state has."""
        served = self.running.served
        return StateCopies(self.copies.files, served.backups, served.launches)

    def copy(self):
        """Copies the state as it is, as when no copy was made before."""
        (self.folder / "state" / COPIED).unlink(missing_ok=True)
        self.copies.copy_when_due()

    def copied(self):
        """The key of a copy of the state as it is."""
        self.copy()
        return self.archives[-1]

    def held(self, key=None):
        """Each file in a copy, by its path."""
        archive = io.BytesIO(self.objects[key or self.copied()])
        with tarfile.open(fileobj=archive) as tar:
            files = {each.name: tar.extractfile(each) for each in tar}
            return {name: file.read() for name, file in files.items() if file is not None}

    def manifest(self, key):
        return json.loads(self.objects[manifest_of(key)])

    def restore(self, key, into):
        bucket = Bucket(BUCKET, self.folder / "r2-landlord")
        credential = read_storage_credential(bucket)
        assert not isinstance(credential, str)
        return restore_state(self.storage, bucket.name, credential, key, into)


def manifest_of(key):
    return key.removesuffix(".dump") + ".manifest.json"


def landlords_table(credential, bucket=BUCKET):
    return f'\n[landlord]\nbucket = "{bucket}"\ncredential = "{credential}"\n'


def names_in(folder):
    return sorted(str(each.relative_to(folder)) for each in folder.rglob("*"))


def passed(result):
    return result.answer is Answer.PASSED


@pytest.fixture
def copying(tmp_path):
    with backing_landlord(tmp_path) as backing:
        key_id, secret = made_up_r2_credential()
        place(tmp_path / "r2-landlord", f"{key_id}:{secret}")
        made = Copying(backing, tmp_path, f"{key_id}:{secret}")
        with made.buckets.open("a") as buckets:
            buckets.write(landlords_table(tmp_path / "r2-landlord"))
        yield made


@pytest.fixture
def into(tmp_path_factory):
    """An empty folder to restore into, apart from the state's own."""
    return tmp_path_factory.mktemp("restored")
