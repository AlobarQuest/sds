"""The read-out ask's made-up files, the ask itself, and the landlord's read replies built from the
contract's keys. Nothing here is real."""

import base64

import pytest

from sds.identity_and_secrets.landlord_launch import LAUNCH_KEY
from sds.identity_and_secrets.landlord_launch_read import (
    CONTENT_KEY,
    FILES_KEY,
    MODE_KEY,
    PATH_KEY,
    REMOVED_KEY,
)
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH

WRITTEN = ("src/app.py", b"print('made up')\n", "100644")
EXECUTABLE = ("bin/run", b"#!/bin/sh\nexit 0\n", "100755")
REMOVED = "old/notes.txt"
SYMLINK = ("docs/latest", b"docs/v2")


def held(path: str, content: bytes, mode: str = "100644") -> dict[str, object]:
    """A file the launch holds, as the landlord's read gives it."""
    return {PATH_KEY: path, MODE_KEY: mode, CONTENT_KEY: base64.b64encode(content).decode()}


def gone(path: str) -> dict[str, object]:
    """A path the commit held and the launch doesn't, as the landlord's read gives it."""
    return {PATH_KEY: path, REMOVED_KEY: True}


# One of each: a regular file, an executable one, a removed one, and a symlink, out of path order.
EVERY_KIND = [
    held(*WRITTEN),
    gone(REMOVED),
    held(*SYMLINK, mode="120000"),
    held(*EXECUTABLE),
]


def read_body(files: object = (), **changed: object) -> dict[str, object]:
    """The landlord's read reply for `LAUNCH`, holding `files` (a list, or as it is when it isn't
    one), with `changed` keys added or replaced."""
    given = list(files) if isinstance(files, list | tuple) else files
    return {LAUNCH_KEY: LAUNCH, FILES_KEY: given} | changed


@pytest.fixture
def read(caller):
    """Asks `caller` to read the changed files out of the launch named `launch`."""

    def asked(launch: object = LAUNCH):
        return caller.read_out(launch)

    return asked
