"""Reading a launch's changed files out (`landlord_launch_read`): every path whose content or mode
differs from the commit the launch was started from, every path added, and every path removed,
compared as git compares a working tree with that commit. Reading changes nothing in the launch,
and it's done only while no step runs (`202` otherwise).

The commit's paths, modes, and blob ids come from GitHub (`MembersCode.tree`), the launch's from a
tar of the member's copy, read twice as a stream: once for each path's mode and blob id and each
`.gitignore`, and again for the content of the paths that changed, so the copy is never held
whole. The second read is checked against the first (rule 30): each path read for its content must
have the mode and blob id the first read gave it; otherwise the copy changed between the two reads,
as a command left running in the background would change it, and the read couldn't check. An
untracked path git ignores (`ignored`) isn't a changed one, and a `.git` folder is never looked
at. A regular file is `100755` when its owner may run it, and `100644` otherwise; a symlink
is `120000`, its content its target. A read past the contract's caps, or a path the round writer
doesn't take, couldn't check.

The launch wrote the copy, so what reading it can cost is bounded too, by the landlord's own caps
(`ReadCaps`): on every entry the tar gives, the ones left out among them, each counted by its path's
name, its link's target, and the size it declares before any of its content is read, and on the time
both reads and the ignore patterns take together. The changed files' paths count against the cap on
what's read out, `MOST_READ_BYTES`, as their content does. The `.gitignore` files kept are at most
`MOST_IGNORE_BYTES` together. Past any of them, the read couldn't check.
"""

import base64
import hashlib
import io
import tarfile
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import IO, Final

from sds.identity_and_secrets.landlord_launch import LAUNCH_KEY
from sds.identity_and_secrets.landlord_launch_read import (
    CONTENT_KEY,
    FILES_KEY,
    MODE_KEY,
    MOST_FILE_BYTES,
    MOST_FILES,
    MOST_READ_BYTES,
    PATH_KEY,
    READ_STATUS,
    REMOVED_KEY,
    is_a_writers_path,
)
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.landlord.answers import Answer, couldnt_check
from sds.landlord.clients import Client
from sds.landlord.commit_archive import SYMLINK_MODE
from sds.landlord.ignored import GITIGNORE, Ignored
from sds.landlord.launches import (
    COMMIT_LABEL,
    MEMBERS_COPY,
    REPOSITORY_LABEL,
    Launches,
    ReadCaps,
    owned,
    unsettled,
)
from sds.landlord.vendors import TreeEntry, VendorFailed
from sds.modules.github.branch_writer import blob_id

RUNS: Final = "100755"
DOES_NOT_RUN: Final = "100644"
PIECE: Final = 1024 * 1024
MOST_IGNORE_BYTES: Final = 8 * 1024 * 1024
type _Archive = Callable[[], AbstractContextManager[IO[bytes]]]


class _Tar(tarfile.TarFile):
    """A tar read as a stream, its list of the entries it gave named for the type checker."""

    members: list[tarfile.TarInfo]


class _Budget:
    """What's left of the caps on one read-out, from when it's made."""

    def __init__(self, caps: ReadCaps) -> None:
        self._caps = caps
        self._deadline = time.monotonic() + caps.seconds

    def check_time(self) -> None:
        if time.monotonic() >= self._deadline:
            raise VendorFailed("reading the launch's copy ran past its time limit")

    def members(self, tar: _Tar) -> Iterator[tarfile.TarInfo]:
        """Each entry of one read of the copy, given before any of its content is read, and only
        while the entries so far, and the bytes they declare and are named by, are within the
        caps."""
        entries = size = 0
        while (member := tar.next()) is not None:
            # The tar keeps every entry it gave, which would hold the whole copy's in memory.
            tar.members.clear()
            entries += 1
            size += member.size + len(_bytes(member.name)) + len(_bytes(member.linkname))
            if entries > self._caps.most_entries:
                raise VendorFailed(
                    f"the launch's copy holds more than {self._caps.most_entries} entries"
                )
            if size > self._caps.most_bytes:
                raise VendorFailed(
                    f"the launch's copy holds more than {self._caps.most_bytes} bytes in all"
                )
            yield member


class _Timed(io.BufferedIOBase):
    """A tar's stream, whose every read checks the time first, so content passed over counts too."""

    def __init__(self, stream: IO[bytes], budget: _Budget) -> None:
        super().__init__()
        self._stream = stream
        self._budget = budget

    def read(self, size: int | None = -1, /) -> bytes:
        self._budget.check_time()
        return self._stream.read(-1 if size is None else size)


@dataclass
class _Held:
    """What the launch's copy holds: each path's mode, blob id, and size, each `.gitignore`'s text
    by its folder, and each hard link's target."""

    entries: dict[str, TreeEntry] = field(default_factory=dict)
    sizes: dict[str, int] = field(default_factory=dict)
    gitignores: dict[str, str] = field(default_factory=dict)
    links: dict[str, str] = field(default_factory=dict)


def read_out(launches: Launches, name: str, client: Client, launch: str) -> Answer:
    with launches.lock(launch):
        found = owned(launches, name, launch)
        if isinstance(found, Answer):
            return found
        if launch in launches.running:
            return Answer(RUNNING_STATUS, {LAUNCH_KEY: launch}, launch)
        unknown = unsettled(launches, launch)
        if unknown is not None:
            return couldnt_check(launch, unknown)
        repository = client.repositories.get(found.labels.get(REPOSITORY_LABEL, ""))
        if repository is None:
            return couldnt_check(launch, "the launch's repository is no longer on the list")
        base = launches.code.tree(repository, found.labels.get(COMMIT_LABEL, ""))
        try:
            budget = _Budget(launches.settings.read_caps)
            return _changes(
                lambda: launches.docker.archive(launch, MEMBERS_COPY), launch, base, budget
            )
        except tarfile.TarError as error:
            reason = f"Docker's tar of the launch's copy can't be read: {type(error).__name__}"
            return couldnt_check(launch, reason)


def _changes(archive: _Archive, launch: str, base: dict[str, TreeEntry], budget: _Budget) -> Answer:
    held = _scan(archive, budget)
    ignored = Ignored(held.gitignores, budget.check_time)
    changed = sorted(
        path
        for path, entry in held.entries.items()
        if (path in base and base[path] != entry) or (path not in base and not ignored(path))
    )
    removed = sorted(path for path in base if path not in held.entries)
    fault = _fault([*changed, *removed], [held.sizes[path] for path in changed])
    if fault is not None:
        return couldnt_check(launch, fault)
    contents = _contents(archive, held, changed, budget)
    files = [
        {PATH_KEY: path, MODE_KEY: held.entries[path].mode, CONTENT_KEY: _base64(contents[path])}
        for path in changed
    ] + [{PATH_KEY: path, REMOVED_KEY: True} for path in removed]
    return Answer(READ_STATUS, {LAUNCH_KEY: launch, FILES_KEY: files}, launch)


def _fault(paths: list[str], sizes: list[int]) -> str | None:
    """Why the changes can't be read out within the contract's caps, before any is read, or None."""
    if len(paths) > MOST_FILES:
        return f"the launch changed more than {MOST_FILES} files"
    if any(size > MOST_FILE_BYTES for size in sizes):
        return f"a changed file holds more than {MOST_FILE_BYTES} bytes"
    if sum(sizes) + sum(len(_bytes(path)) for path in paths) > MOST_READ_BYTES:
        return f"the changed files and their paths hold more than {MOST_READ_BYTES} bytes"
    if not all(is_a_writers_path(path) for path in paths):
        return "the launch changed a path the round writer doesn't take"
    return None


def _base64(content: bytes) -> str:
    return base64.b64encode(content).decode()


def _tar(stream: IO[bytes], budget: _Budget) -> _Tar:
    return _Tar.open(fileobj=_Timed(stream, budget), mode="r|")


def _path(member: tarfile.TarInfo) -> str | None:
    """The member's path in the member's copy, or None for the copy itself or a `.git` folder."""
    _, _, path = member.name.partition("/")
    if not path or ".git" in path.split("/"):
        return None
    return path


def _scan(archive: _Archive, budget: _Budget) -> _Held:
    held, ignore_bytes = _Held(), 0
    with archive() as stream, _tar(stream, budget) as tar:
        for member in budget.members(tar):
            path = _path(member)
            if path is None:
                continue
            if member.isreg():
                mode = RUNS if member.mode & 0o100 else DOES_NOT_RUN
                if path.rsplit("/", 1)[-1] == GITIGNORE:
                    ignore_bytes += member.size
                    if ignore_bytes > MOST_IGNORE_BYTES:
                        raise VendorFailed(
                            f"the launch's .gitignore files pass {MOST_IGNORE_BYTES} bytes"
                        )
                    content = _read(tar, member)
                    held.gitignores[path.rpartition("/")[0]] = content.decode("utf-8", "replace")
                    held.entries[path] = TreeEntry(mode, blob_id(content))
                else:
                    held.entries[path] = TreeEntry(mode, _streamed_blob_id(tar, member))
                held.sizes[path] = member.size
            elif member.issym():
                held.entries[path] = TreeEntry(SYMLINK_MODE, blob_id(_target(member)))
                held.sizes[path] = len(_target(member))
            elif member.islnk():
                target = _path(tarfile.TarInfo(member.linkname))
                if target not in held.entries:
                    # A target the read left out, such as one under `.git`, would drop the path
                    # from the changes, so the read can't say what the launch changed.
                    raise VendorFailed("a hard link's target isn't in the launch's copy")
                held.entries[path] = held.entries[target]
                held.sizes[path] = held.sizes[target]
                held.links[path] = target
    return held


def _contents(
    archive: _Archive, held: _Held, changed: list[str], budget: _Budget
) -> dict[str, bytes]:
    """The content of each changed path, from a second read of the copy, each as the first read
    gave its mode and blob id."""
    wanted = set(changed) | {held.links[path] for path in changed if path in held.links}
    contents: dict[str, bytes] = {}
    with archive() as stream, _tar(stream, budget) as tar:
        for member in budget.members(tar):
            path = _path(member)
            if path is None or path not in wanted:
                continue
            if member.isreg():
                content = _read(tar, member)
                entry = TreeEntry(RUNS if member.mode & 0o100 else DOES_NOT_RUN, blob_id(content))
            elif member.issym():
                content = _target(member)
                entry = TreeEntry(SYMLINK_MODE, blob_id(content))
            else:
                continue
            if entry != held.entries[path]:
                raise VendorFailed("the launch's copy changed between its two reads")
            contents[path] = content
    for path in changed:
        if path in held.links:
            contents[path] = contents[held.links[path]]
    if set(changed) - set(contents):
        raise VendorFailed("the launch's copy changed between its two reads")
    return {path: contents[path] for path in changed}


def _streamed_blob_id(tar: tarfile.TarFile, member: tarfile.TarInfo) -> str:
    """Git's blob id of a file of any size, read a piece at a time."""
    extracted = tar.extractfile(member)
    if extracted is None:
        raise VendorFailed("a file in the launch's copy can't be read")
    hashed = hashlib.sha1(f"blob {member.size}\0".encode(), usedforsecurity=False)
    while piece := extracted.read(PIECE):
        hashed.update(piece)
    return hashed.hexdigest()


def _read(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    extracted = tar.extractfile(member)
    if extracted is None:
        raise VendorFailed("a file in the launch's copy can't be read")
    content = extracted.read(MOST_FILE_BYTES + 1)
    if len(content) > MOST_FILE_BYTES:
        raise VendorFailed(f"a file in the launch's copy holds more than {MOST_FILE_BYTES} bytes")
    return content


def _target(member: tarfile.TarInfo) -> bytes:
    return _bytes(member.linkname)


def _bytes(name: str) -> bytes:
    """A path's name as the launch's copy holds it."""
    return name.encode("utf-8", "surrogateescape")
