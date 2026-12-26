"""Rule 8: the house rules aren't the client's choice. Only the Warden's login switches one, only
house rule 4 or 5, and only on the path that's for it, which adds no other kind of entry."""

import pytest

from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.record.member_parts import HouseRuleSwitched
from tests.instance.web.parts.conftest import STORED, directive, limit, refused, switched
from tests.instance.web.parts.test_rule_7 import EVERY_PATH

OTHERS = [each.number for each in HOUSE_RULES if each.number not in (4, 5)]


@pytest.mark.parametrize("rule", [*OTHERS, 0, -4, 8, True, "4", 4.0, None, [4]])
@pytest.mark.parametrize("on", [True, False])
def test_rule_8_any_other_house_rule_is_refused(send_switch, member_record, rule, on):
    kept = list(member_record.kept)
    assert send_switch(switched(on, house_rule=rule)) == refused("NOT_AN_ANSWER")
    assert member_record.kept == kept


def test_rule_8_the_clients_login_switches_nothing_on_any_path(
    client, headers, token, member_record
):
    kept = list(member_record.kept)
    for path in EVERY_PATH:
        response = client.post(path, json=switched(), headers=headers(token))
        assert response.status_code in {400, 405}
    assert member_record.kept == kept


def test_rule_8_the_warden_switches_one_only_on_its_own_path(
    client, headers, wardens_token, member_record
):
    kept = list(member_record.kept)
    for path in EVERY_PATH:
        if path != "/switches":
            response = client.post(path, json=switched(), headers=headers(wardens_token))
            assert response.status_code in {400, 405}
    assert member_record.kept == kept


@pytest.mark.parametrize("body", [directive(), limit(), limit(None), {"fingerprint": "sha256:0"}])
def test_rule_8_the_path_writes_no_other_kind(send_switch, member_record, body):
    kept = list(member_record.kept)
    assert send_switch(body) == refused("NOT_AN_ANSWER")
    assert send_switch(switched() | body) == refused("NOT_AN_ANSWER")
    assert member_record.kept == kept
    assert send_switch(switched()) == STORED
    [added] = member_record.kept[len(kept) :]
    assert type(added) is HouseRuleSwitched
