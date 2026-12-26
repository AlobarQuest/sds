"""The Warden's switch of house rule 4 or 5 for one member, on `POST /switches`: what's recorded,
and each refusal, which records nothing. The instance numbers a switch from the count the page was
shown, so one made on an old page is never recorded, and a resend adds nothing."""

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.wire import MOST_REASON_BYTES
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_parts import HouseRuleSwitched
from tests.instance.web.client_paths.conftest import CantCheck
from tests.instance.web.parts.conftest import (
    MEMBER,
    OTHER,
    STORED,
    THE_WARDEN,
    refused,
    switched,
)
from tests.instance.web.wardens_read.conftest import Counts
from tests.members_and_directives.changes_in_force.conftest import switch


@pytest.mark.parametrize("rule", [4, 5])
def test_a_rule_is_switched_off_on_and_off_again_each_as_its_own_entry(
    send_switch, member_record, rule
):
    before = list(member_record.kept)
    for changes, on in enumerate((False, True, False)):
        body = switched(on, changes, house_rule=rule, reason=f"reason {changes}")
        assert send_switch(body) == STORED
    # Every earlier entry is still there, and nothing but switches was added.
    assert member_record.kept[: len(before)] == before
    added = member_record.kept[len(before) :]
    assert [type(entry) for entry in added] == [HouseRuleSwitched] * 3
    assert [(each.member, each.rule, each.number, each.on, each.reason) for each in added] == [
        (MEMBER, rule, 1, False, "reason 0"),
        (MEMBER, rule, 2, True, "reason 1"),
        (MEMBER, rule, 3, False, "reason 2"),
    ]
    assert {each.by for each in added} == {THE_WARDEN}


def test_each_rule_has_its_own_count(send_switch):
    assert send_switch(switched()) == STORED
    assert send_switch(switched(house_rule=5)) == STORED


def test_a_switch_to_the_state_already_in_force_is_refused(send_switch, member_record):
    assert send_switch(switched(on=True)) == refused("ALREADY_SWITCHED")
    assert member_record.switches() == []
    assert send_switch(switched()) == STORED
    assert send_switch(switched(changes=1)) == refused("ALREADY_SWITCHED")
    assert send_switch(switched(on=True, changes=1)) == STORED
    assert send_switch(switched(on=True, changes=2)) == refused("ALREADY_SWITCHED")
    assert [each.on for each in member_record.switches()] == [False, True]


def test_a_resend_by_the_same_person_is_stored_and_adds_nothing(send_switch, member_record):
    for _ in range(2):
        assert send_switch(switched()) == STORED
    assert len(member_record.switches()) == 1


@pytest.mark.parametrize(
    "second", [switched(reason="another reason"), switched(on=True)], ids=["a reason", "a state"]
)
def test_another_switch_from_a_page_shown_before_the_last_one_is_refused(
    send_switch, member_record, second
):
    assert send_switch(switched()) == STORED
    assert send_switch(second) == refused("CHANGED_SINCE")
    assert len(member_record.switches()) == 1


def test_the_same_switch_by_another_person_isnt_a_resend(
    client_for, headers, wardens_token, send_switch, member_record
):
    assert send_switch(switched()) == STORED
    another = Counts(wardens_token, Actor(ActorKind.WARDEN, "another-made-up-warden"))
    client = client_for(wardens_checker=another)
    response = client.post("/switches", json=switched(), headers=headers(wardens_token))
    assert (response.status_code, response.json()) == refused("CHANGED_SINCE")
    assert len(member_record.switches()) == 1


@pytest.mark.parametrize("shown", [0, 1, 3], ids=["two before", "one before", "one ahead"])
def test_a_count_thats_neither_now_nor_a_resend_is_refused(send_switch, member_record, shown):
    assert send_switch(switched()) == STORED
    assert send_switch(switched(on=True, changes=1)) == STORED
    body = switched(changes=shown, reason="a third reason")
    assert send_switch(body) == refused("CHANGED_SINCE")
    assert len(member_record.switches()) == 2


def test_a_switch_that_loses_the_race_is_refused(send_switch, member_record):
    first = switch(4, 1, on=False, member=MEMBER)
    member_record.meanwhile = lambda: member_record.add(first)
    assert send_switch(switched()) == refused("CHANGED_SINCE")
    assert member_record.switches() == [first]


def test_a_member_that_isnt_the_clients_onboarded_one_is_refused(send_switch, member_record):
    kept = list(member_record.kept)
    for name in (OTHER.name, "member-never-heard-of"):
        assert send_switch(switched(member=name)) == refused("NOT_A_MEMBER")
    assert member_record.kept == kept


def test_a_record_that_cant_be_read_is_couldnt_check_and_records_nothing(
    send_switch, member_record
):
    member_record.unread = {MEMBER}
    assert send_switch(switched()) == (503, {"taken": "couldn't check"})
    assert member_record.switches() == []


def test_a_reason_as_long_as_the_cap_is_kept(send_switch, member_record):
    assert send_switch(switched(reason="é" * (MOST_REASON_BYTES // 2))) == STORED
    assert len(member_record.switches()) == 1


def test_a_login_that_couldnt_be_checked_records_nothing(
    client_for, headers, wardens_token, member_record
):
    client = client_for(wardens_checker=CantCheck())
    response = client.post("/switches", json=switched(), headers=headers(wardens_token))
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})
    assert member_record.switches() == []


def test_the_credential_and_then_the_login_are_checked_before_anything_else(
    client, send_switch, headers, wardens_token, member_record
):
    member_record.unread = {MEMBER}
    other = SecretValue("made-up-token-of-no-one")
    assert send_switch(switched(house_rule=1), other) == refused("LOGIN_REFUSED")
    sent = headers(other) | {"X-Change-Manager-Credential": "made-up-other"}
    assert client.post("/switches", json=switched(), headers=sent).status_code == 403
