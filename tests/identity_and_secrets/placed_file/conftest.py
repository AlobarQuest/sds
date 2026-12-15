"""Placed files under `tmp_path`, a made-up value of the landlord credential's shape, and a
made-up placed source that counts its reads, for any part that reads a placed value.

No value here is real.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue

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


@dataclass
class Source:
    """A placed source that gives `answer`, or raises `raises`, and counts its reads."""

    answer: object
    raises: Exception | None = None
    reads: int = 0

    def read(self) -> object:
        self.reads += 1
        if self.raises is not None:
            raise self.raises
        return self.answer

    def holds(self, value: SecretValue) -> None:
        """From now on the source gives `value`, as a rotation in place does."""
        self.answer = CredentialAnswer(Read.THE_VALUE, value)


def source_of(value: SecretValue) -> Source:
    return Source(CredentialAnswer(Read.THE_VALUE, value))
