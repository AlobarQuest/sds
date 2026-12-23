"""One copy of the landlord's state, as it's stored: a tar of its files (`state_files`), and beside
it a manifest, the JSON object `{"size", "sha256", "files"}`: the tar's size and SHA-256, and each
file's `path`, `size`, and `sha256`, in the tar's order.

Both are under the keys every backup has (`landlord_backup`), with `STATE_COPY` where a database's
name goes, so a copy's time is in its key. Both are read back from outside, so each is checked
before it's used (rule 30): a manifest by `manifest_from`, a path by `is_inside`, and a tar by
`files_of`.
"""

import hashlib
import json
import re
import tarfile
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from io import BytesIO
from typing import IO, Final, TypeGuard

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_backup import SHA256_HEX, SHA256_KEY, SIZE_KEY
from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.backup_settings import MOST_DUMP_BYTES

STATE_COPY: Final = "landlord-state"
FILES: Final = "files"
PATH: Final = "path"
FILE_KEYS: Final = frozenset({PATH, SIZE_KEY, SHA256_KEY})
# The most bytes a manifest may be: room for more than 100,000 records.
MOST_MANIFEST: Final = 32 * 1024 * 1024
_PATH: Final = re.compile(r"[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*")


class NotTheCopy(Exception):
    """The archive isn't what its manifest names. The message says how, by a path at most."""


@dataclass(frozen=True)
class Held:
    path: str
    size: int
    sha256: str


@dataclass(frozen=True)
class StateManifest:
    size: int
    sha256: str
    files: tuple[Held, ...]

    def as_json(self) -> bytes:
        files = [asdict(each) for each in self.files]
        return json.dumps({SIZE_KEY: self.size, SHA256_KEY: self.sha256, FILES: files}).encode()


def is_inside(path: str) -> bool:
    """Whether `path` is a plain one under the folder it's restored into."""
    return _PATH.fullmatch(path) is not None and not {".", ".."} & set(path.split("/"))


def write_archive(file: IO[bytes], given: Iterable[tuple[str, bytes]]) -> StateManifest:
    """Writes each of `given`, a path and a content, into `file`, a new one, and gives the
    manifest."""
    held = []
    with tarfile.open(fileobj=file, mode="w") as tar:
        for path, content in given:
            entry = tarfile.TarInfo(path)
            entry.mode, entry.size = 0o600, len(content)
            tar.addfile(entry, BytesIO(content))
            held.append(Held(path, len(content), hashlib.sha256(content).hexdigest()))
    size = file.tell()
    return StateManifest(size, FileBody(file, size).sha256().hex(), tuple(held))


def manifest_from(given: bytes) -> StateManifest | None:
    """The manifest `given` holds, or None when it isn't one. Its paths aren't judged here."""
    read = object_from(given) if len(given) <= MOST_MANIFEST else None
    if read is None or set(read) != {SIZE_KEY, SHA256_KEY, FILES}:
        return None
    size, sha256, files = read[SIZE_KEY], read[SHA256_KEY], read[FILES]
    if not _is_a_size(size) or size < 1 or not _is_a_sha256(sha256):
        return None
    if not isinstance(files, list) or not files or not all(map(_is_held, files)):
        return None
    if len({each[PATH] for each in files}) != len(files):
        return None
    return StateManifest(size, sha256, tuple(Held(**each) for each in files))


def _is_a_size(given: object) -> TypeGuard[int]:
    return isinstance(given, int) and type(given) is int and 0 <= given <= MOST_DUMP_BYTES


def _is_a_sha256(given: object) -> TypeGuard[str]:
    return isinstance(given, str) and SHA256_HEX.fullmatch(given) is not None


def _is_held(given: object) -> bool:
    return (
        isinstance(given, dict)
        and set(given) == FILE_KEYS
        and isinstance(given[PATH], str)
        and _is_a_size(given[SIZE_KEY])
        and _is_a_sha256(given[SHA256_KEY])
    )


def files_of(file: IO[bytes], manifest: StateManifest) -> Iterator[tuple[str, bytes]]:
    """Each file in the archive, by its path, checked against `manifest` as it's given; `NotTheCopy`
    for an archive that isn't the one the manifest names, by its hash or by any file in it."""
    if FileBody(file, manifest.size).sha256().hex() != manifest.sha256:
        raise NotTheCopy("the archive isn't the one its manifest names")
    file.seek(0)
    left = list(manifest.files)
    try:
        with tarfile.open(fileobj=file, mode="r:") as tar:
            for entry in tar:
                named = left.pop(0) if left else None
                if named is None or not entry.isreg():
                    raise NotTheCopy("the archive holds what its manifest doesn't name")
                if (entry.name, entry.size) != (named.path, named.size):
                    raise NotTheCopy(f"the archive holds something else for {named.path}")
                read = tar.extractfile(entry)
                content = b"" if read is None else read.read()
                if hashlib.sha256(content).hexdigest() != named.sha256:
                    raise NotTheCopy(f"{named.path} isn't the one the manifest names")
                yield named.path, content
    except tarfile.TarError as error:
        raise NotTheCopy(f"the archive can't be read: {type(error).__name__}") from None
    if left:
        raise NotTheCopy(f"the archive doesn't hold {left[0].path}")
