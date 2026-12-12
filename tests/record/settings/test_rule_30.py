"""Rule 30: a `Proposed` row's settings are read strictly. A body whose settings can't be read, or
hold a value a proposal version refuses, is the record's refusal, and repeats neither name nor
value."""

import pytest

from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from tests.record.settings.conftest import NAME, WITH_SETTINGS, WORDS, proposed_of

BODY = WITH_SETTINGS.content()
HELD = {"name": NAME, "value": f"50-{WORDS}"}


def _with(*settings):
    return BODY | {"settings": list(settings)}


@pytest.mark.parametrize(
    "body",
    [
        {name: value for name, value in BODY.items() if name != "settings"},
        BODY | {"settings": None},
        BODY | {"settings": HELD},
        BODY | {"settings": NAME},
        _with([NAME, f"50-{WORDS}"]),
        _with(NAME),
        _with({"name": NAME}),
        _with({"value": f"50-{WORDS}"}),
        _with(HELD | {f"more-{WORDS}": "x"}),
        _with({"name": NAME, f"value-{WORDS}": "50"}),
        _with(HELD | {"name": 7}),
        _with(HELD | {"value": 50}),
        _with(HELD | {"value": None}),
        _with(HELD | {"name": " "}),
        _with(HELD | {"value": ""}),
    ],
    ids=[
        "missing",
        "null",
        "an object, not a list",
        "text",
        "a pair",
        "an entry that's text",
        "a value missing",
        "a name missing",
        "a key more",
        "another key",
        "a name that isn't text",
        "a value that's a number",
        "a value that's null",
        "a blank name",
        "a blank value",
    ],
)
def test_rule_30_a_row_whose_settings_cant_be_read_isnt_read_and_isnt_repeated(work, body):
    row = row_of(proposed_of(work))
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row | {"body": body, "number": 1})
    message = str(refused.value)
    assert "settings" in message
    assert WORDS not in message


@pytest.mark.parametrize(
    "body",
    [
        _with(HELD, HELD | {"value": f"60-{WORDS}"}),
        _with(HELD | {"name": f"ANOTHER_{WORDS}"}),
        _with(HELD | {"name": "app"}),
    ],
    ids=["a name twice", "a name on no list", "a name on the list as a database"],
)
def test_rule_30_a_row_whose_settings_the_version_refuses_isnt_read_and_isnt_repeated(work, body):
    row = row_of(proposed_of(work))
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row | {"body": body, "number": 1})
    # The version's own refusal can repeat what it holds, so the record names only its type.
    assert str(refused.value).endswith("can't be read: ValueError")
    assert WORDS not in str(refused.value)
