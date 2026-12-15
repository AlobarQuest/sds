"""The one JSON object a body from outside SDS holds: each key named once at every depth, and no
constant JSON doesn't have."""

import pytest

from sds.checks.json_object import list_from, object_from


def test_one_json_object_is_read():
    assert object_from(b'{"a": 1, "b": {"c": [true, null]}}') == {"a": 1, "b": {"c": [True, None]}}


@pytest.mark.parametrize(
    "body",
    [
        b'{"a": 1, "b": {"c": [true, null]}}',
        b'{"a": 1, "a": 2}',
        b'{"a": {"b": 1, "b": 1}}',
        b'{"a": NaN}',
        b"[]",
        b"not json",
    ],
)
def test_text_reads_the_same_as_its_bytes(body):
    assert object_from(body.decode()) == object_from(body)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not json",
        b"[]",
        b"[{}]",
        b'"text"',
        b"1",
        b"1.5",
        b"null",
        b'{"a": 1, "a": 2}',
        b'{"a": {"b": 1, "b": 1}}',
        b'{"a": [{"b": 1, "b": 2}]}',
        b'{"a": NaN}',
        b'{"a": Infinity}',
        b'{"a": -Infinity}',
        b'{"a": [Infinity]}',
        b"\xff",
        b"[" * 100_000,
        b'{"a":' * 100_000,
    ],
)
def test_anything_else_is_no_object(body):
    assert object_from(body) is None


def test_one_json_array_is_read():
    assert list_from(b'[{"a": 1}, 2]') == [{"a": 1}, 2]


@pytest.mark.parametrize(
    "body",
    [b'{"a": 1}', b'[{"b": 1, "b": 2}]', b"[NaN]", b'[1], "x": [2]', b"\xff", b"[" * 100_000],
)
def test_anything_else_is_no_array(body):
    assert list_from(body) is None
