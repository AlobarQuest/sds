"""The reads of what's in force for each of the client's onboarded members, `GET /record/parts` and
`GET /warden/record/parts`: each directive and version limit, removed ones included, with how many
changes its subject has had, and its house rules: the client is told which are off, and the Warden
each that can be switched, with its switches and the last one's time and reason. A member whose
record can't be read is given as unread, never as one with nothing set."""

import pytest

from sds.members_and_directives.kinds_of_change import TO_A_NEW_MAJOR_VERSION
from sds.record.member_entries import Reported
from sds.record.member_parts import DirectiveSet, VersionLimitSet
from sds.record.samples import CLIENT, INSTANCE, NOON
from tests.instance.web.parts.conftest import (
    DEPENDENCY,
    KIND,
    MEMBER,
    OTHER,
    answered,
    directive,
    limit,
)
from tests.members_and_directives.changes_in_force.conftest import onboard, switch

NOTHING_SET = {
    "directives": [{"directive": KIND, "on": False, "changes": 0, "on_offer": True}],
    "version_limits": [],
    "house_rules_off": [],
}
NEVER_SWITCHED = [
    {"house_rule": rule, "on": True, "changes": 0, "at": None, "reason": None} for rule in (4, 5)
]
FOR_THE_WARDEN = {
    name: value for name, value in NOTHING_SET.items() if name != "house_rules_off"
} | {"house_rules": NEVER_SWITCHED}
PATHS = ("/record/parts", "/warden/record/parts")


def test_a_member_with_nothing_set_shows_what_it_could_turn_on(parts):
    assert parts() == {MEMBER.name: NOTHING_SET}


def test_each_part_is_shown_with_its_changes_and_a_removed_one_stays(parts, send, member_record):
    for body in (directive(), directive("remove", 1), limit(), limit("9.0.0", 1), limit(None, 2)):
        assert send(body)[0] == 200
    assert send(limit("2.0.0", version_limit="@scope/dep"))[0] == 200
    member_record.add(switch(4, 1, on=False, member=MEMBER))
    member_record.add(switch(5, 1, on=False, member=MEMBER))
    member_record.add(switch(5, 2, on=True, member=MEMBER))

    assert parts() == {
        MEMBER.name: {
            "directives": [{"directive": KIND, "on": False, "changes": 2, "on_offer": True}],
            "version_limits": [
                {"version_limit": "@scope/dep", "below": "2.0.0", "changes": 1},
                {"version_limit": DEPENDENCY, "below": None, "changes": 3},
            ],
            "house_rules_off": [4],
        }
    }


def test_a_part_set_before_there_were_changes_counts_and_so_does_one_not_on_offer(
    parts, member_record
):
    common = {"member": MEMBER, "by": CLIENT, "at": NOON}
    member_record.add(DirectiveSet(**common, kind=TO_A_NEW_MAJOR_VERSION.name))
    member_record.add(VersionLimitSet(**common, dependency=DEPENDENCY, below="8.0.0"))

    shown = parts()[MEMBER.name]
    assert shown["directives"][1:] == [
        {"directive": TO_A_NEW_MAJOR_VERSION.name, "on": True, "changes": 1, "on_offer": False}
    ]
    assert shown["version_limits"] == [
        {"version_limit": DEPENDENCY, "below": "8.0.0", "changes": 1}
    ]


def test_a_member_that_isnt_onboarded_isnt_shown(parts, member_record):
    member_record.add(
        Reported(member=OTHER, by=INSTANCE, at=NOON, fact="a fact", happened="it happened")
    )
    assert list(parts()) == [MEMBER.name]


@pytest.mark.parametrize("path", PATHS)
def test_a_member_whose_record_cant_be_read_is_unread_and_the_others_are_shown(
    client, headers, token, wardens_token, member_record, path
):
    onboard(member_record, OTHER)
    member_record.unread = {MEMBER}
    sent = headers(wardens_token if "warden" in path else token)
    response = client.get(path, headers=sent)
    assert response.status_code == 200
    assert response.json() == {
        "members": [
            {"member": MEMBER.name, "parts": None},
            {
                "member": OTHER.name,
                "parts": FOR_THE_WARDEN if "warden" in path else NOTHING_SET,
            },
        ]
    }


@pytest.mark.parametrize("path", PATHS)
def test_members_that_cant_be_listed_are_couldnt_check(
    client, headers, token, wardens_token, member_record, monkeypatch, path
):
    def cant(_client):
        raise LookupError("zz-a-rows-text")

    monkeypatch.setattr(member_record, "members", cant)
    sent = headers(wardens_token if "warden" in path else token)
    assert answered(client.get(path, headers=sent)) == (503, {"taken": "couldn't check"})


def test_the_two_reads_differ_only_in_the_house_rules(
    client, headers, token, wardens_token, send, member_record
):
    send(limit())
    member_record.add(switch(4, 1, on=False, member=MEMBER))
    last = switch(4, 2, on=True, member=MEMBER)
    member_record.add(last)
    replies = [
        client.get(path, headers=headers(sent)).json()
        for path, sent in zip(PATHS, (token, wardens_token), strict=True)
    ]
    [clients], [wardens] = (reply["members"] for reply in replies)
    assert clients["parts"].pop("house_rules_off") == []
    assert wardens["parts"].pop("house_rules") == [
        {
            "house_rule": 4,
            "on": True,
            "changes": 2,
            "at": last.at.isoformat(),
            "reason": last.reason,
        },
        NEVER_SWITCHED[1],
    ]
    assert clients == wardens
