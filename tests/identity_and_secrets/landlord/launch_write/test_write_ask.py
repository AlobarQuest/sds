"""What the write ask takes: the round writer's own changes, within the read-out's caps, at a step
from 1. Anything else is the caller's mistake, refused with `ValueError` before anything is sent, in
words that never repeat a path or a file's content."""

import pytest

from sds.identity_and_secrets.landlord_launch_read import (
    MOST_FILE_BYTES,
    MOST_FILES,
    MOST_READ_BYTES,
)
from sds.identity_and_secrets.landlord_launch_write import Write
from sds.modules.github.branch_writer import Removed, Written
from tests.identity_and_secrets.landlord.launch_write.conftest import REMOVED, WRITTEN

# Made up and distinctive, so a test can show no error repeats a path or a file's content.
PATH = "-".join(("made", "up", "path", "k3"))
CONTENT = "-".join(("made", "up", "content", "k3")).encode()
# Whole files of the most bytes, as many as the read-out's whole cap holds.
WHOLE = MOST_READ_BYTES // MOST_FILE_BYTES

REFUSED_ASKS = {
    "no changes": {"files": ()},
    "no changes, as a list": {"files": []},
    "past the most files": {"files": tuple(Removed(f"f{n}") for n in range(MOST_FILES + 1))},
    "a file past the most bytes": {
        "files": (Written(PATH, CONTENT + b"x" * (MOST_FILE_BYTES + 1 - len(CONTENT)), "100644"),)
    },
    "past the most bytes in all": {
        "files": tuple(
            Written(f"{PATH}/{n}", CONTENT + b"x" * (MOST_FILE_BYTES - len(CONTENT)), "100644")
            for n in range(WHOLE)
        )
        + (Written(f"{PATH}/last", b"x", "100644"),)
    },
    "two changes for one path": {"files": (Written(PATH, CONTENT, "100644"), Removed(PATH))},
    "one change given twice": {"files": (Removed(PATH), Removed(PATH))},
    "a path given as text": {"files": (PATH,)},
    "a change given as its fields": {"files": ((PATH, CONTENT, "100644"),)},
    "a change given as an entry": {"files": ({"path": PATH, "removed": True},)},
    "nothing in place of a change": {"files": (WRITTEN, None)},
    "files given as one change": {"files": WRITTEN},
    "files given as text": {"files": PATH},
    "files given as a set": {"files": {REMOVED}},
    "a step of 0": {"step": 0},
    "a step of -1": {"step": -1},
    "a step of true": {"step": True},
    "a step of 1.0": {"step": 1.0},
    "a step given as text": {"step": "1"},
    "no step": {"step": None},
}


@pytest.mark.parametrize("changed", REFUSED_ASKS.values(), ids=REFUSED_ASKS.keys())
def test_an_ask_of_another_shape_raises_with_nothing_sent(write, landlord, placed, changed):
    with pytest.raises(ValueError) as raised:
        write(**changed)
    assert landlord.sent == []
    assert placed.reads == 0
    assert PATH not in str(raised.value)
    assert CONTENT.decode() not in str(raised.value)


@pytest.mark.usefixtures("launched")
def test_an_ask_at_each_cap_is_sent(write):
    most = tuple(Removed(f"f{n}") for n in range(MOST_FILES))
    assert write(files=most).answer is Write.WRITTEN
    whole = tuple(Written(f"f{n}", b"x" * MOST_FILE_BYTES, "100644") for n in range(WHOLE))
    assert write(step=2, files=whole).answer is Write.WRITTEN


@pytest.mark.parametrize("mode", ["120000", "160000", "040000", "100664", "644"])
def test_no_change_holds_a_symlinks_or_another_kinds_mode(mode):
    # D-169's condition 2: the ask takes only `Written`, which never holds a symlink's mode, so no
    # ask makes a symlink or any path but a regular file.
    with pytest.raises(ValueError):
        Written("docs/latest", b"docs/v2", mode)
