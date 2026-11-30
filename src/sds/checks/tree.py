"""The files in this repository's tree, and the text each one holds."""

import os
import stat
from pathlib import Path

from sds.checks.run_check import CouldntCheckError

# Tool output and other checkouts, at the root only.
NOT_OURS = frozenset(
    {".git", ".venv", ".worktrees", ".superpowers", ".pytest_cache", ".ruff_cache", "dist"}
)


def files_in(root: Path) -> list[Path]:
    files: list[Path] = []
    for directory, directories, names in os.walk(root, onerror=_raise):
        here = Path(directory).relative_to(root)
        if here == Path("."):
            directories[:] = [name for name in directories if name not in NOT_OURS]
            names = [name for name in names if name not in NOT_OURS]
        # A linked directory isn't walked, so it's reported as a file.
        linked = [name for name in directories if (root / here / name).is_symlink()]
        files += [here / name for name in names + linked]
    return sorted(path for path in files if not _is_made_by_a_machine(path))


def _raise(error: OSError) -> None:
    """os.walk skips a directory it can't read unless it's told otherwise."""
    raise error


def _is_made_by_a_machine(path: Path) -> bool:
    """Finder and Python write these wherever they run, and they aren't text."""
    if path.name == ".DS_Store":
        return True
    return path.suffix == ".pyc" and path.parent.name == "__pycache__"


def text_of(root: Path, path: Path) -> str:
    """A link's text is the path it holds, which is what git stores."""
    try:
        mode = (root / path).lstat().st_mode
        if stat.S_ISLNK(mode):
            return os.readlink(root / path)
        if not stat.S_ISREG(mode):
            raise CouldntCheckError(f"{path} can't be read: it isn't a file")
        text = (root / path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise CouldntCheckError(f"{path} can't be read: {error}") from error
    if "\0" in text:
        raise CouldntCheckError(f"{path} can't be read: it isn't UTF-8 text")
    return text
