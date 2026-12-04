"""Reading one object's fields: whether a field is there and not yet read."""

from sds.record.fields import Fields


def test_a_field_is_there_until_it_is_read():
    fields = Fields({"kind": None, "happened": "a backup ran"})
    assert fields.has("kind")
    assert fields.has("happened")
    assert not fields.has("values")
    fields.text("happened")
    assert not fields.has("happened")
    assert fields.text_or_none("kind") is None
    assert not fields.has("kind")
