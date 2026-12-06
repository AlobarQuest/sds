"""The one JSON object a reply's body holds, as Change Manager reads it: each key named once, and no
constant JSON doesn't have."""

import pytest

from sds.change_manager.json_object import object_from


def test_one_json_object_is_read():
    assert object_from(b'{"a": 1, "b": {"c": [true, null]}}') == {"a": 1, "b": {"c": [True, None]}}


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not json",
        b"[]",
        b'"text"',
        b"1",
        b"null",
        b'{"a": 1, "a": 2}',
        b'{"a": {"b": 1, "b": 1}}',
        b'{"a": NaN}',
        b'{"a": Infinity}',
        b'{"a": -Infinity}',
        b"\xff",
        b"[" * 100_000,
    ],
)
def test_anything_else_is_no_object(body):
    assert object_from(body) is None
