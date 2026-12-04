"""Rule 30: what the record gives back is checked before it's used.

A `Made` row whose body can't be read, or holds a candidate that's refused, is the record's
refusal, and repeats nothing.
"""

import pytest

from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from tests.record.made.conftest import CANDIDATE, made_of

BODY = CANDIDATE.content()
NOT_AN_ENTRY = "what it may touch has an entry that isn't a kind and an item, as two texts"


@pytest.mark.parametrize(
    ("body", "why"),
    [
        ({"base": BODY["base"], "statement": BODY["statement"]}, "it has no commit"),
        (BODY | {"base": None}, "a commit and its base, or neither"),
        (BODY | {"commit": "secret-ish"}, "commit is 40 lowercase hex characters"),
        (BODY | {"commit": BODY["base"]}, "commit is its own base"),
        (BODY | {"statement": "secret-ish"}, "its statement isn't what was added"),
        (BODY | {"statement": [["a database", "secret-ish", "x"]]}, NOT_AN_ENTRY),
        (BODY | {"statement": [["a secret-ish kind", "app"]]}, "has a kind that isn't declared"),
        (BODY | {"statement": [["a file path in the member", "secret-ish/"]]}, "names a folder"),
        (BODY | {"statement": [["a file path in the member", "secret-ish"]]}, "names a file"),
        (BODY | {"statement": [["a database", ""]]}, "is blank"),
        (BODY | {"statement": [["a database", "app"], ["a database", "app"]]}, "an item twice"),
        ({"commit": None, "base": None, "statement": []}, "a commit, a statement, or both"),
        (BODY | {"secret-ish": 1}, "it holds something more"),
    ],
)
def test_rule_30_a_body_that_cant_be_read_is_refused_and_not_repeated(work, body, why):
    row = row_of(made_of(work))
    with pytest.raises(UnreadableEntryError, match=why) as refused:
        entry_of(row | {"body": body, "number": 1})
    assert "secret-ish" not in str(refused.value)


@pytest.mark.parametrize("name", ["", "another", "candidate "])
def test_rule_30_a_row_under_another_name_cant_be_read(work, name):
    row = row_of(made_of(work))
    with pytest.raises(UnreadableEntryError, match="can't be read whole"):
        entry_of(row | {"name": name, "number": 1})
