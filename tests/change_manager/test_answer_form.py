"""The forms' one strict reader: a body's fields, each named at most once and each one of the
fields given, or none for a body that doesn't decode as UTF-8, doesn't parse strictly, repeats a
name, or names another field. Which fields must be present, and their values, are each form's own
(`test_answer_route.py`, `acceptance/test_the_form.py`)."""

import pytest

from sds.change_manager.answer_form import fields_of

FIELDS = frozenset({"one", "two"})


@pytest.mark.parametrize(
    ("body", "given"),
    [
        (b"", {}),
        (b"one=a", {"one": "a"}),
        (b"two=&one=a", {"one": "a", "two": ""}),
        (b"one=%C3%A9+b", {"one": "é b"}),
    ],
)
def test_a_body_gives_its_fields(body, given):
    assert fields_of(body, FIELDS) == given


@pytest.mark.parametrize(
    "body",
    [
        b"one=a&one=a",
        b"one=a&one=b",
        b"one=a&three=c",
        b"three=c",
        b"one=\xff",
        b"one=%FF",
        b"one=a&&two=b",
        b"one",
        b"one=a&two=b&one=c",
    ],
)
def test_a_body_that_doesnt_read_strictly_gives_none(body):
    assert fields_of(body, FIELDS) is None
