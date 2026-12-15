"""The placed source's contract, at home beside `PlacedFile`: its answer, and `read_placed`, which
gives any placed value or the reason it couldn't be read, naming the value and never holding it.

The landlord caller's module gives the same `CredentialAnswer` and `PlacedCredential`, and the
landlord contract's `read_credential` is `read_placed` for the landlord credential, with its shape.
"""

import re

import pytest

from sds.identity_and_secrets import landlord, landlord_replies
from sds.identity_and_secrets.placed_file import (
    CredentialAnswer,
    PlacedCredential,
    PlacedFile,
    read_placed,
)
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.placed_file.conftest import VALUE, Place, Source, source_of

NAMED = "the made-up value"
# A made-up shape: "mu_" and six lowercase letters.
SHAPE = re.compile(r"mu_[a-z]{6}")


def test_the_landlord_callers_module_gives_the_same_answer_and_source():
    assert landlord.CredentialAnswer is CredentialAnswer
    assert landlord.PlacedCredential is PlacedCredential


def test_a_value_is_given():
    assert read_placed(source_of(SecretValue("anything")), NAMED) == SecretValue("anything")


def test_a_value_of_the_shape_is_given():
    assert read_placed(source_of(SecretValue("mu_abcdef")), NAMED, SHAPE) == SecretValue(
        "mu_abcdef"
    )


@pytest.mark.parametrize("value", ["mu_abcdefg", "xmu_abcdef", "mu_abc", "mu_ABCDEF"])
def test_a_value_not_fully_of_the_shape_isnt_given(value):
    reason = read_placed(source_of(SecretValue(value)), NAMED, SHAPE)
    assert reason == "the made-up value isn't of its shape"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (Source(CredentialAnswer(Read.NOT_THERE)), "the made-up value isn't there"),
        (
            Source(CredentialAnswer(Read.COULDNT_CHECK, reason="mu_abcdef is in the file")),
            "the made-up value couldn't be read",
        ),
        (Source("mu_abcdef"), "the made-up value's source gave what isn't an answer"),
        (
            Source(None, raises=OSError("mu_abcdef at /made/up/path")),
            "the made-up value couldn't be read: OSError",
        ),
    ],
)
def test_a_failed_read_gives_a_reason_that_names_the_value_and_never_holds_it(source, expected):
    reason = read_placed(source, NAMED, SHAPE)
    assert isinstance(reason, str)
    assert reason == expected
    assert "mu_abcdef" not in reason
    assert "/made/up/path" not in reason
    assert source.reads == 1


def test_a_placed_file_is_read_at_each_call(place: Place):
    path = place()
    placed = PlacedFile(path)
    assert read_placed(placed, NAMED) == SecretValue(VALUE)
    path.unlink()
    assert read_placed(placed, NAMED) == "the made-up value isn't there"


def test_read_credential_reads_the_landlord_credential_with_its_name():
    assert (
        landlord_replies.read_credential(Source(CredentialAnswer(Read.NOT_THERE)))
        == "the landlord credential isn't there"
    )
