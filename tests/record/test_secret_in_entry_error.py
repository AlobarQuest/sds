"""A refusal keeps its kinds when it is copied or pickled."""

import copy
import pickle

import pytest

from sds.record.errors import SecretInEntryError

REFUSAL = SecretInEntryError("Stopped holds a secret's shape: a, b", ("a", "b"))


@pytest.mark.parametrize(
    "duplicate",
    [copy.copy, copy.deepcopy, lambda error: pickle.loads(pickle.dumps(error))],
    ids=["copy", "deepcopy", "pickle"],
)
def test_a_copy_of_a_refusal_keeps_its_message_and_kinds(duplicate):
    again = duplicate(REFUSAL)
    assert str(again) == str(REFUSAL)
    assert again.kinds == ("a", "b")


def test_a_refusal_made_without_kinds_has_none_after_a_copy():
    assert copy.copy(SecretInEntryError("x")).kinds == ()
