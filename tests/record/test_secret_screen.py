"""The screen's parts: its samples, and what it reads in a row."""

import pytest

from sds.checks.secret_shapes import SECRET_SHAPES
from sds.record.errors import CantBeKeptError
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.secret_screen import texts_in


def test_there_is_one_sample_of_each_shape_in_its_order():
    assert [kind for kind, _ in SECRET_SAMPLES] == [kind for kind, _ in SECRET_SHAPES]
    for number, ((_, value), (_, pattern)) in enumerate(zip(SECRET_SAMPLES, SECRET_SHAPES)):
        matches = pattern.search(f"a {value}") is not None
        assert matches, f"sample {number} isn't its shape"


def test_every_string_at_any_depth_is_read():
    row = {"a": "one", "b": [1, None, {"c": ("two", 2.5)}], "d": True}
    assert list(texts_in(row)) == ["a", "one", "b", "c", "two", "d"]


def test_a_value_of_a_type_it_doesnt_know_is_refused():
    with pytest.raises(CantBeKeptError, match="bytes"):
        list(texts_in({"a": b"x"}))
