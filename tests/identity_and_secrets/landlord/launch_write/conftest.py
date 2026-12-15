"""The write ask's made-up files, the ask itself, and the landlord's write replies built from the
contract's keys. Nothing here is real."""

import pytest

from sds.identity_and_secrets.landlord_launch import LAUNCH_KEY, Start
from sds.identity_and_secrets.landlord_launch_read import FILES_KEY, PATH_KEY, REMOVED_KEY
from sds.identity_and_secrets.landlord_launch_run import STEP_KEY
from sds.identity_and_secrets.landlord_launch_write import BLOB_KEY
from sds.modules.github.branch_writer import Removed, Written, blob_id
from tests.identity_and_secrets.landlord.conftest import NOW
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, START

STEP = 1
WRITTEN = Written("src/app.py", b"print('made up')\n", "100644")
EXECUTABLE = Written("bin/run", b"#!/bin/sh\nexit 0\n", "100755")
REMOVED = Removed("old/notes.txt")
# One of each kind, out of path order, so a test can show the ask keeps its own order.
EVERY_KIND = (WRITTEN, REMOVED, EXECUTABLE)
WRITE = {"launch": LAUNCH, "step": STEP, "files": EVERY_KIND}


def entry(change: Written | Removed) -> dict[str, object]:
    """The landlord's entry for `change`, written or removed."""
    if isinstance(change, Removed):
        return {PATH_KEY: change.path, REMOVED_KEY: True}
    return {PATH_KEY: change.path, BLOB_KEY: blob_id(change.content)}


def written_body(files=EVERY_KIND, **changed: object) -> dict[str, object]:
    """The landlord's written reply for `files` at `STEP` of `LAUNCH`, its entries built from
    `files` when they're changes, with `changed` keys added or replaced."""
    entries = [entry(each) if isinstance(each, Written | Removed) else each for each in files]
    return {LAUNCH_KEY: LAUNCH, STEP_KEY: STEP, FILES_KEY: entries} | changed


@pytest.fixture
def launched(caller):
    """Starts the launch `START` names, so a write has one to write into."""
    answer = caller.start_launch(**(START | {"now": NOW}))
    assert answer.answer is Start.STARTED
    assert answer.launch == LAUNCH
    return answer


@pytest.fixture
def write(caller):
    """Asks `caller` to write `EVERY_KIND` as `STEP` of `LAUNCH`, with `changed` values in place."""

    def asked(**changed: object):
        return caller.write_files(**(WRITE | changed))

    return asked
