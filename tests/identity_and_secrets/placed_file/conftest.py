"""Placed files under `tmp_path`, and a made-up value of the landlord credential's shape.

No value here is real.
"""

from collections.abc import Callable
from pathlib import Path

import pytest

# Joined when the tests run, so no file holds a whole made-up secret: the landlord credential's
# prefix and 43 characters of base64url.
VALUE = (
    "sds" + "l_" + "-".join(("made", "up", "placed", "file", "value", "for", "a", "test0Zab12x"))
)
ROTATED = "sds" + "l_" + "-".join(("made", "up", "placed", "file", "value", "rotated", "tes9abcdQ"))
# A directory name no reason may hold, so a test sees whether a reason names the path.
MARKED_DIRECTORY = "marked-directory-q4x"

type Place = Callable[..., Path]


@pytest.fixture
def place(tmp_path: Path) -> Place:
    """Writes `content` to a file under a marked directory, with `mode`, and gives its path."""
    directory = tmp_path / MARKED_DIRECTORY
    directory.mkdir()

    def placed(content: str | bytes = VALUE, mode: int = 0o400, name: str = "credential") -> Path:
        path = directory / name
        path.write_bytes(content.encode() if isinstance(content, str) else content)
        path.chmod(mode)
        return path

    return placed
