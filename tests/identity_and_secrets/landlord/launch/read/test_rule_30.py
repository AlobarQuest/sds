"""Rule 30, the read-out ask's part: the landlord's reply is checked before it's used.

A read reply is exactly the launch asked and its files, each entry exactly a file the launch holds
or a path removed, of the contract's shape and within its bounds; a running or gone reply is
exactly the launch asked; a 403 is exactly the one refusal. Anything else is couldn't check, and no
part of the reply reaches the reason.
"""

import base64

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_read import (
    MOST_FILE_BYTES,
    MOST_FILES,
    MOST_READ_BYTES,
    READ_STATUS,
    ReadOut,
)
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, MARKER, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch.read.conftest import (
    WRITTEN,
    gone,
    held,
    read_body,
)

GOOD = held(*WRITTEN)
CONTENT = base64.b64encode(WRITTEN[1]).decode()

MALFORMED_READS = {
    "not JSON": f"not json {MARKER}".encode(),
    "an array": f'["{MARKER}"]'.encode(),
    "a key given twice": f'{{"launch": "{LAUNCH}", "files": [], "launch": "{MARKER}"}}'.encode(),
    "another key": read_body(detail=MARKER),
    "no files": {"launch": LAUNCH},
    "no launch": {"files": []},
    "another launch": read_body(launch=OTHER_LAUNCH),
    "a launch that isn't text": read_body(launch=[MARKER]),
    "files that aren't a list": read_body(files={"path": MARKER}),
    "files given as text": read_body(files=MARKER),
    "an entry that isn't an object": read_body([MARKER]),
    "an entry with another key": read_body([GOOD | {"detail": MARKER}]),
    "an entry without its mode": read_body([{"path": WRITTEN[0], "content": CONTENT}]),
    "an entry without its content": read_body([{"path": WRITTEN[0], "mode": "100644"}]),
    "an entry without its path": read_body([{"mode": "100644", "content": CONTENT}]),
    "a removed entry without its path": read_body([{"removed": True}]),
    "an entry with both content and removed": read_body([GOOD | {"removed": True}]),
    "removed that's false": read_body([gone("a.txt") | {"removed": False}]),
    "removed that's 1": read_body([gone("a.txt") | {"removed": 1}]),
    "removed given as text": read_body([gone("a.txt") | {"removed": "true"}]),
    "a path that isn't text": read_body([GOOD | {"path": [MARKER]}]),
    "a removed path that isn't text": read_body([{"path": 7, "removed": True}]),
    "a mode that isn't text": read_body([GOOD | {"mode": 100644}]),
    "a mode of a submodule": read_body([GOOD | {"mode": "160000"}]),
    "a mode of a folder": read_body([GOOD | {"mode": "040000"}]),
    "a mode git doesn't have": read_body([GOOD | {"mode": "100777"}]),
    "a mode of a marker": read_body([GOOD | {"mode": MARKER}]),
    "content that isn't text": read_body([GOOD | {"content": [MARKER]}]),
    "content that isn't base64": read_body([GOOD | {"content": f"{MARKER}!"}]),
    "content without its padding": read_body([GOOD | {"content": CONTENT.rstrip("=")}]),
    "content in URL-safe base64": read_body([held("a", b"\xfb\xff") | {"content": "-_8="}]),
    "content with a line break": read_body([GOOD | {"content": f"{CONTENT[:4]}\n{CONTENT[4:]}"}]),
    "content that isn't ASCII": read_body([GOOD | {"content": "é" * 4}]),
    "a .git path": read_body([held(".git/config", b"x")]),
    "a .git path removed": read_body([gone(".git/hooks/pre-commit")]),
    "an absolute path": read_body([held("/etc/passwd", b"x")]),
    "a path with a NUL": read_body([held("a\x00b", b"x")]),
    "a path with a .. segment": read_body([gone("../outside")]),
    "a path that names a folder": read_body([held("src/", b"x")]),
    "a blank path": read_body([held(" ", b"x")]),
    "an empty path": read_body([gone("")]),
    "two entries for one path": read_body([GOOD, gone(WRITTEN[0])]),
    "a symlink and a file for one path": read_body([held("a", b"b", "120000"), held("a", b"c")]),
    "too many files": read_body([gone(f"f{number}") for number in range(MOST_FILES + 1)]),
    "a file past the most bytes": read_body([held("big", b"x" * (MOST_FILE_BYTES + 1))]),
    "a symlink past the most bytes": read_body(
        [held("big", b"x" * (MOST_FILE_BYTES + 1), "120000")]
    ),
    "a read past the most bytes": read_body(
        [
            held(f"f{number}", b"x" * MOST_FILE_BYTES)
            for number in range(MOST_READ_BYTES // MOST_FILE_BYTES + 1)
        ]
    ),
}


@pytest.mark.parametrize("body", MALFORMED_READS.values(), ids=MALFORMED_READS.keys())
def test_rule_30_a_read_reply_of_another_shape_is_couldnt_check(read, landlord, body):
    landlord.answer(reply(READ_STATUS, body))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert (answer.files, answer.unwritable) == (None, None)
    assert MARKER not in answer.reason


def test_rule_30_a_read_at_each_bound_is_read(read, landlord):
    landlord.answer(
        reply(READ_STATUS, read_body([gone(f"f{number}") for number in range(MOST_FILES)]))
    )
    assert len(read().files) == MOST_FILES
    whole = MOST_READ_BYTES // MOST_FILE_BYTES
    files = [held(f"f{number}", b"x" * MOST_FILE_BYTES) for number in range(whole)]
    landlord.answer(reply(READ_STATUS, read_body(files)))
    answer = read()
    assert answer.answer is ReadOut.READ
    assert sum(len(change.content) for change in answer.files) == MOST_READ_BYTES


def test_rule_30_a_read_past_the_most_bytes_stops_before_the_entries_after_it(read, landlord):
    past = MOST_READ_BYTES // MOST_FILE_BYTES + 1
    files = [held(f"f{number}", b"x" * MOST_FILE_BYTES) for number in range(past)]
    landlord.answer(reply(READ_STATUS, read_body([*files, GOOD | {"mode": MARKER}])))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert answer.reason == f"the landlord's files hold more than {MOST_READ_BYTES} bytes"


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (RUNNING_STATUS, {"launch": OTHER_LAUNCH}),
        (RUNNING_STATUS, {"launch": LAUNCH, "files": []}),
        (RUNNING_STATUS, {}),
        (ENDED_STATUS, {"launch": OTHER_LAUNCH}),
        (ENDED_STATUS, {"launch": LAUNCH, "detail": MARKER}),
        (ENDED_STATUS, b"gone"),
        (REFUSED_STATUS, {REFUSED_KEY: MARKER}),
        (REFUSED_STATUS, {REFUSED_KEY: "not_on_the_list", "launch": LAUNCH}),
    ],
)
def test_rule_30_a_running_gone_or_refused_reply_of_another_shape_is_couldnt_check(
    read, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert MARKER not in answer.reason


def test_rule_30_the_landlords_text_never_reaches_a_reason(read, landlord):
    landlord.answer(reply(500, f"Traceback: {MARKER}".encode()))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert MARKER not in answer.reason
