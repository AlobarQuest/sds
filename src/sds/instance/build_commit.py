"""The build's commit: the full id of the commit an image was built from (D-142). The image writes
it, from its one build argument, to `COMMIT_FILE`, and the code reads it from there.

`COMMIT_FIELD` is the one field the model names for every app's running commit: Change Manager
replies with it, and the running-commit module reads it. This is the one place it's written."""

from pathlib import Path
from typing import Final

from sds.checks.word_list import COMMIT

COMMIT_FILE: Final = Path("/opt/sds/commit")
COMMIT_FIELD: Final = "revision"


def read_commit(path: Path) -> str | None:
    """The commit at `path`, 40 lowercase hex and a newline or none, or None when there's no file
    there or it doesn't hold one."""
    try:
        text = path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError):
        # Not swallowed: no commit is an answer, and the caller refuses to start on it.
        return None
    commit = text.removesuffix("\n")
    return commit if COMMIT.fullmatch(commit) else None
