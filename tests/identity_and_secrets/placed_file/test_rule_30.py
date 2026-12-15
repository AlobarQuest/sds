"""Rule 30, the placed file's part: what the landlord placed is checked before it's used.

The file is checked on its opened descriptor: a regular file, not a symlink, the process's own,
with no write bit and nothing for group or others, not empty, within the cap, and UTF-8. Whatever
fails a check couldn't be checked, never the value, and `read_credential` refuses it.
"""

import os

import pytest

from sds.identity_and_secrets.landlord_replies import read_credential
from sds.identity_and_secrets.placed_file import LARGEST_FILE, PlacedFile
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.placed_file.conftest import VALUE, Place

FAILING = {
    "a group read bit": {"mode": 0o440},
    "an others read bit": {"mode": 0o404},
    "a write bit": {"mode": 0o600},
    "write and read for everyone": {"mode": 0o644},
    "nothing in it": {"content": b""},
    "more than the cap": {"content": "x" * (LARGEST_FILE + 1)},
    "bytes not of UTF-8": {"content": b"\xc3\x28" + VALUE.encode()},
}


@pytest.mark.parametrize("how", FAILING)
def test_rule_30_a_file_that_fails_a_check_is_never_the_value(place: Place, how: str):
    placed = PlacedFile(place(**FAILING[how]))
    answer = placed.read()
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert read_credential(placed) == "the landlord credential couldn't be read"


def test_rule_30_a_symlink_is_never_followed(place: Place):
    link = place().parent / "link"
    link.symlink_to(place(name="target"))
    assert PlacedFile(link).read().answer is Read.COULDNT_CHECK
    assert read_credential(PlacedFile(link)) == "the landlord credential couldn't be read"


def test_rule_30_a_file_another_user_owns_is_never_the_value(place: Place, monkeypatch):
    path = place()
    another = os.geteuid() + 1
    monkeypatch.setattr(os, "geteuid", lambda: another)
    assert PlacedFile(path).read().answer is Read.COULDNT_CHECK
    assert read_credential(PlacedFile(path)) == "the landlord credential couldn't be read"


def test_rule_30_a_value_not_of_the_shape_is_refused(place: Place):
    path = place(content=VALUE[:-1])
    assert PlacedFile(path).read().value == SecretValue(VALUE[:-1])
    assert read_credential(PlacedFile(path)) == "the landlord credential isn't of its shape"
