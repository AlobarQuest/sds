"""Rule 32, the Warden's switch: it turns off only a house rule that can be turned off. A switch of
any other is refused on its path, and nothing is added to the record."""

import pytest

from sds.members_and_directives.house_rules import HOUSE_RULES
from tests.instance.web.parts.conftest import refused, switched


@pytest.mark.parametrize(
    "number", [rule.number for rule in HOUSE_RULES if not rule.can_be_turned_off]
)
def test_rule_32_a_switch_of_a_house_rule_thats_always_on_is_refused(
    send_switch, member_record, number
):
    assert send_switch(switched(house_rule=number)) == refused("NOT_AN_ANSWER")
    assert member_record.switches() == []
