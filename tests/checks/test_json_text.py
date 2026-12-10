"""A call's JSON text: compact, the same for the same body, its keys in the order given."""

import math

import pytest

from sds.checks.json_text import compact_text


def test_the_same_body_gives_the_same_text():
    assert compact_text({"a": 1, "b": [True, None]}) == compact_text({"a": 1, "b": [True, None]})


def test_the_text_is_compact():
    assert compact_text({"a": 1, "b": [True, None]}) == '{"a":1,"b":[true,null]}'


def test_the_keys_keep_the_order_given():
    assert compact_text({"b": 1, "a": 2}) == '{"b":1,"a":2}'


def test_text_that_isnt_ascii_is_kept_as_it_is():
    assert compact_text({"name": "café ☕"}) == '{"name":"café ☕"}'


@pytest.mark.parametrize("constant", [math.nan, math.inf, -math.inf])
def test_a_constant_json_doesnt_have_is_refused(constant):
    with pytest.raises(ValueError):
        compact_text({"a": constant})
