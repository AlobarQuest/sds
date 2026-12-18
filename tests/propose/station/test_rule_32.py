"""Rule 32 at Propose's draft station: the draft's tries can only narrow what the code allows."""

import pytest

from sds.propose.draft_tries import DRAFT_TRIES, MOST_TRIES
from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import WORDS, ScriptedModel, asked, replied, station


def test_rule_32_the_setting_allows_no_more_tries_than_the_code():
    assert DRAFT_TRIES.highest == MOST_TRIES
    assert not DRAFT_TRIES.allows(MOST_TRIES + 1)
    assert not DRAFT_TRIES.allows(0)


@pytest.mark.parametrize("tries", [0, MOST_TRIES + 1, "3", True, None])
def test_rule_32_a_value_the_setting_doesnt_allow_is_refused_by_its_name(tries):
    with pytest.raises(ValueError, match=DRAFT_TRIES.name):
        station(ScriptedModel(), tries=tries)


def test_rule_32_fewer_tries_narrow_the_sends():
    model = ScriptedModel(replied(WORDS), replied(reply()))
    drafting = station(model, tries=1)
    assert [drafting.call(asked()) for _ in range(2)] == [None, None]
    assert len(model.sent) == 1
