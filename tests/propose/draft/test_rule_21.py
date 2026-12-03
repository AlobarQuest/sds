"""Rule 21 at Propose: reading the same reply a second time gives an equal answer."""

import pytest

from tests.propose.draft.conftest import LIMIT, flag, items, read, reply


@pytest.mark.parametrize(
    "text",
    [reply(), flag("too vague"), reply(may_touch=items(LIMIT + 1)), reply(restatement=7), "x"],
    ids=["drafted", "flagged", "too big", "refused", "not a draft"],
)
def test_rule_21_the_same_reply_read_twice_gives_an_equal_answer(text):
    assert read(text) == read(text)
