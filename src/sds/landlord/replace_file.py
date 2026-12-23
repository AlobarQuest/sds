"""Replaces one of the landlord's own files whole, its list or a record, so a reader sees the old
one or the new one, and so does a landlord started after a crash."""

import os
import secrets
from pathlib import Path


def replace_file(path: Path, data: bytes) -> None:
    """Puts `data` at `path`, for the landlord's user alone: the file is flushed to disk before the
    rename, and its folder after it. An `OSError` leaves no part of a file behind."""
    written = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(written, flags, 0o600), "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(written, path)
        flush_folder(path.parent)
    except OSError:
        written.unlink(missing_ok=True)
        raise


def flush_folder(folder: Path) -> None:
    """Puts on disk which files `folder` holds, and under which names."""
    descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
