"""Reading one object's fields: whether a field is there and not yet read."""

import pytest

from sds.record.fields import FieldError, Fields


def test_a_field_is_there_until_it_is_read():
    fields = Fields({"kind": None, "happened": "a backup ran"})
    assert fields.has("kind")
    assert fields.has("happened")
    assert not fields.has("values")
    fields.text("happened")
    assert not fields.has("happened")
    assert fields.text_or_none("kind") is None
    assert not fields.has("kind")


def test_an_object_s_own_fields_are_read_as_strictly_or_null_is_none():
    fields = Fields({"held": {"name": "a"}, "none": None})
    assert fields.fields_or_none("none") is None
    held = fields.fields_or_none("held")
    assert held is not None
    assert held.text("name") == "a"
    held.end()
    fields.end()


@pytest.mark.parametrize("value", ["a", ["a"], 7])
def test_a_field_that_isnt_an_object_or_null_isnt_read(value):
    with pytest.raises(FieldError, match="its held isn't what was added"):
        Fields({"held": value}).fields_or_none("held")


def test_a_missing_object_isnt_read():
    with pytest.raises(FieldError, match="it has no held"):
        Fields({}).fields_or_none("held")
