"""Rule 30, the write ask's part: the landlord's reply is checked before it's used.

A written reply is exactly the launch and step asked and one entry for each file asked, in the
ask's order, each naming the path asked and, for a file written, the blob of the content asked, for
a path removed, that it's removed. A running reply is exactly the launch and step asked; a path
refused is exactly those and one of the ask's paths; gone is exactly the launch asked; a 403 is
exactly the one refusal. Anything else is couldn't check, since the landlord did something else
under that step, and no part of the reply reaches the reason.
"""

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.landlord_launch_write import (
    PATH_REFUSED_STATUS,
    WRITTEN_STATUS,
    Write,
    WriteAnswer,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_writer import blob_id
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, MARKER, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch_write.conftest import (
    EXECUTABLE,
    REMOVED,
    STEP,
    WRITTEN,
    entry,
    written_body,
)
from tests.identity_and_secrets.landlord.test_rule_30 import not_of_the_shape

GOOD = [entry(WRITTEN), entry(REMOVED), entry(EXECUTABLE)]
OTHER_BLOB = blob_id(b"something else")

MALFORMED_WRITES = {
    "not JSON": f"not json {MARKER}".encode(),
    "an array": f'["{MARKER}"]'.encode(),
    "a key given twice": (
        f'{{"launch": "{LAUNCH}", "step": 1, "files": [], "launch": "{MARKER}"}}'.encode()
    ),
    "another key": written_body(detail=MARKER),
    "no files": {"launch": LAUNCH, "step": STEP},
    "no step": {"launch": LAUNCH, "files": GOOD},
    "no launch": {"step": STEP, "files": GOOD},
    "another launch": written_body(launch=OTHER_LAUNCH),
    "a launch that isn't text": written_body(launch=[MARKER]),
    "another step": written_body(step=STEP + 1),
    "a step given as true": written_body(step=True),
    "a step given as 1.0": written_body(step=1.0),
    "a step given as text": written_body(step="1"),
    "files that aren't a list": written_body(files={"path": MARKER}),
    "files given as text": written_body(files=MARKER),
    "fewer entries than asked": written_body(GOOD[:2]),
    "no entries": written_body([]),
    "more entries than asked": written_body([*GOOD, entry(REMOVED)]),
    "entries out of order": written_body([GOOD[1], GOOD[0], GOOD[2]]),
    "an entry that isn't an object": written_body([MARKER, *GOOD[1:]]),
    "an entry with another key": written_body([GOOD[0] | {"detail": MARKER}, *GOOD[1:]]),
    "an entry without its blob": written_body([{"path": WRITTEN.path}, *GOOD[1:]]),
    "an entry without its path": written_body([{"blob": blob_id(WRITTEN.content)}, *GOOD[1:]]),
    "a removed entry without its path": written_body([GOOD[0], {"removed": True}, GOOD[2]]),
    "an entry with both a blob and removed": written_body([GOOD[0] | {"removed": True}, *GOOD[1:]]),
    "a written entry given as its content": written_body(
        [{"path": WRITTEN.path, "mode": "100644", "content": MARKER}, *GOOD[1:]]
    ),
    "another path": written_body([GOOD[0] | {"path": "other.py"}, *GOOD[1:]]),
    "a path that isn't text": written_body([GOOD[0] | {"path": [MARKER]}, *GOOD[1:]]),
    "a removed path that isn't text": written_body(
        [GOOD[0], {"path": 7, "removed": True}, GOOD[2]]
    ),
    "another blob": written_body([GOOD[0] | {"blob": OTHER_BLOB}, *GOOD[1:]]),
    "the blob of the other file": written_body(
        [GOOD[0] | {"blob": blob_id(EXECUTABLE.content)}, *GOOD[1:]]
    ),
    "a blob given in capitals": written_body(
        [GOOD[0] | {"blob": blob_id(WRITTEN.content).upper()}, *GOOD[1:]]
    ),
    "a blob that isn't text": written_body([GOOD[0] | {"blob": 7}, *GOOD[1:]]),
    "a blob of a marker": written_body([GOOD[0] | {"blob": MARKER}, *GOOD[1:]]),
    "a file written in place of a removed one": written_body(
        [GOOD[0], {"path": REMOVED.path, "blob": blob_id(b"")}, GOOD[2]]
    ),
    "a file removed in place of a written one": written_body(
        [{"path": WRITTEN.path, "removed": True}, *GOOD[1:]]
    ),
    "removed that's false": written_body([GOOD[0], GOOD[1] | {"removed": False}, GOOD[2]]),
    "removed that's 1": written_body([GOOD[0], GOOD[1] | {"removed": 1}, GOOD[2]]),
    "removed given as text": written_body([GOOD[0], GOOD[1] | {"removed": "true"}, GOOD[2]]),
}


@pytest.mark.parametrize("body", MALFORMED_WRITES.values(), ids=MALFORMED_WRITES.keys())
def test_rule_30_a_written_reply_that_isnt_the_ask_is_couldnt_check(write, landlord, body):
    landlord.answer(reply(WRITTEN_STATUS, body))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert MARKER not in answer.reason


def test_rule_30_a_written_reply_that_is_the_ask_is_written(write, landlord):
    landlord.answer(reply(WRITTEN_STATUS, written_body(GOOD)))
    assert write() == WriteAnswer(Write.WRITTEN)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (RUNNING_STATUS, {"launch": OTHER_LAUNCH, "step": STEP}),
        (RUNNING_STATUS, {"launch": LAUNCH, "step": STEP + 1}),
        (RUNNING_STATUS, {"launch": LAUNCH, "step": True}),
        (RUNNING_STATUS, {"launch": LAUNCH}),
        (RUNNING_STATUS, {"launch": LAUNCH, "step": STEP, "detail": MARKER}),
        (PATH_REFUSED_STATUS, {"launch": LAUNCH, "step": STEP, "path": "not-asked.py"}),
        (PATH_REFUSED_STATUS, {"launch": LAUNCH, "step": STEP, "path": [MARKER]}),
        (PATH_REFUSED_STATUS, {"launch": LAUNCH, "step": STEP + 1, "path": WRITTEN.path}),
        (PATH_REFUSED_STATUS, {"launch": OTHER_LAUNCH, "step": STEP, "path": WRITTEN.path}),
        (PATH_REFUSED_STATUS, {"launch": LAUNCH, "step": STEP}),
        (
            PATH_REFUSED_STATUS,
            {"launch": LAUNCH, "step": STEP, "path": WRITTEN.path, "detail": MARKER},
        ),
        (PATH_REFUSED_STATUS, f"refused {MARKER}".encode()),
        (ENDED_STATUS, {"launch": OTHER_LAUNCH}),
        (ENDED_STATUS, {"launch": LAUNCH, "step": STEP}),
        (ENDED_STATUS, b"gone"),
        (REFUSED_STATUS, {REFUSED_KEY: MARKER}),
        (REFUSED_STATUS, {REFUSED_KEY: "not_on_the_list", "launch": LAUNCH}),
    ],
)
def test_rule_30_a_running_refused_or_gone_reply_of_another_shape_is_couldnt_check(
    write, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.path is None
    assert MARKER not in answer.reason


def test_rule_30_a_refused_path_given_as_one_of_the_asks_is_path_refused(write, landlord):
    for change in (WRITTEN, REMOVED):
        body = {"launch": LAUNCH, "step": STEP, "path": change.path}
        landlord.answer(reply(PATH_REFUSED_STATUS, body))
        assert write() == WriteAnswer(Write.PATH_REFUSED, path=change.path)


def test_rule_30_the_landlords_text_never_reaches_a_reason(write, landlord):
    landlord.answer(reply(500, f"Traceback: {MARKER}".encode()))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert MARKER not in answer.reason


@pytest.mark.parametrize("value", list(not_of_the_shape()))
def test_rule_30_a_placed_credential_not_of_its_shape_is_couldnt_check_and_sends_nothing(
    write, placed, landlord, value
):
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(not_of_the_shape()[value]))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert "isn't of its shape" in answer.reason
    assert landlord.sent == []
    assert placed.reads == 1


@pytest.mark.usefixtures("launched")
def test_rule_30_a_placed_credential_of_its_shape_is_sent(write, landlord):
    landlord.sent.clear()
    assert write().answer is Write.WRITTEN
    [sent] = landlord.sent
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
