"""Reading GitHub's archive of a commit: a gzipped tar from outside SDS, trusted for nothing
(rule 30).

`files_in` reads it as a stream, in memory, and writes nothing. The unpacked size and the number
of entries are capped as it's read, so an archive that grows past either is refused with the rest
unread. Every entry sits in the archive's one folder, named as GitHub likes; past it, an entry's
path must be one the round writer takes, and each entry is a folder, a regular file, or a symlink.
A file or a symlink the commit's tree doesn't hold, or one given twice, refuses the archive.

A file is given only when its kind and its git blob id are the tree's. One that differs, or that
the archive leaves out, isn't given: the caller compares what it gets with the tree. An archive's
own modes are GitHub's choice, so they're never read; the tree has git's.
"""

import gzip
import io
import tarfile
import zlib
from collections.abc import Mapping
from typing import Final

from sds.identity_and_secrets.landlord_launch_read import is_a_writers_path
from sds.landlord.vendors import TreeEntry, VendorFailed
from sds.modules.github.branch_writer import blob_id

SYMLINK_MODE: Final = "120000"
# The most files and bytes a copied commit may hold.
MOST_FILES: Final = 10_000
MOST_BYTES: Final = 128 * 1024 * 1024
# The files, with room for the folders, which a tree's files only imply.
MOST_ENTRIES: Final = 3 * MOST_FILES
# The files' bytes, and for each entry its header, a long path's own header, and its padding.
MOST_UNPACKED: Final = MOST_BYTES + MOST_ENTRIES * 2048


class _Capped(io.BufferedIOBase):
    """The archive unpacked as it's read, and no further than `MOST_UNPACKED`."""

    def __init__(self, archive: bytes) -> None:
        self._unpacked = gzip.GzipFile(fileobj=io.BytesIO(archive))
        self._left = MOST_UNPACKED

    def read(self, size: int | None = -1, /) -> bytes:
        read = self._unpacked.read(size)
        self._left -= len(read)
        if self._left < 0:
            raise VendorFailed(f"GitHub's archive unpacks to more than {MOST_UNPACKED} bytes")
        return read


def files_in(archive: bytes, tree: Mapping[str, TreeEntry]) -> dict[str, bytes]:
    """The content of each file and symlink of `tree` that `archive` holds as the tree does, by its
    path; a symlink's is its target. Raises `VendorFailed` for an archive that's refused."""
    try:
        with tarfile.open(
            fileobj=_Capped(archive), mode="r|", encoding="utf-8", errors="surrogateescape"
        ) as tar:
            return _files(tar, tree)
    except (tarfile.TarError, zlib.error, EOFError, OSError, ValueError) as error:
        # Not swallowed: an archive that can't be read is couldn't check, naming only the error's
        # type, since its text can quote the archive.
        raise VendorFailed(f"GitHub's archive can't be read: {type(error).__name__}") from None


def _files(tar: tarfile.TarFile, tree: Mapping[str, TreeEntry]) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    seen: set[str] = set()
    top: str | None = None
    for number, member in enumerate(tar, start=1):
        if number > MOST_ENTRIES:
            raise VendorFailed(f"GitHub's archive holds more than {MOST_ENTRIES} entries")
        folder, _, path = member.name.partition("/")
        top = folder if top is None else top
        if folder != top or not is_a_writers_path(top):
            raise VendorFailed("GitHub's archive isn't all in one folder")
        if member.isdir() and not path:
            continue
        if not is_a_writers_path(path):
            raise VendorFailed("a path in GitHub's archive isn't one a launch takes")
        if member.isdir():
            continue
        if path not in tree:
            raise VendorFailed("GitHub's archive holds a file the commit doesn't")
        if path in seen:
            raise VendorFailed("GitHub's archive holds a file twice")
        seen.add(path)
        content = _content(tar, member)
        is_symlink = tree[path].mode == SYMLINK_MODE
        if member.issym() is is_symlink and blob_id(content) == tree[path].blob:
            found[path] = content
    return found


def _content(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    if member.issym():
        return member.linkname.encode("utf-8", "surrogateescape")
    # A sparse file can claim any size and hold almost nothing, so the cap wouldn't see it.
    if not member.isreg() or member.issparse():
        raise VendorFailed("an entry in GitHub's archive isn't a file, a symlink, or a folder")
    content = tar.extractfile(member)
    if content is None:
        raise VendorFailed("a file in GitHub's archive has no content")
    return content.read()
