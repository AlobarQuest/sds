"""Rule 22 at Propose: nothing a model returns decides.

A model's flag is only a flag: it comes to the Warden, called by a model, and it builds nothing. The
client and the member come from the caller, never from the draft. A model never says the work's kind
of change, the dependency it moves, or a setting's value, so a draft that holds any of them is
refused, and every version a draft makes holds none.
"""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import CaseForTheWarden
from sds.propose.draft import DRAFT_PARTS, Drafted, Refusal, Refused, ToTheWarden, read_draft
from sds.propose.stage import ASK
from tests.propose.draft.conftest import CLIENT, MEMBER, flag, items, read, reply


@pytest.mark.parametrize("case", CaseForTheWarden)
def test_rule_22_a_flag_comes_to_the_warden_called_by_a_model_and_nothing_else(case):
    assert read(flag(case.value)) == ToTheWarden(case=case, by=ActorKind.MODEL)


@pytest.mark.parametrize("part", ["client", "member"])
def test_rule_22_a_draft_that_names_the_client_or_the_member_is_refused(part):
    assert read(reply(**{part: "someone-else"})) == Refused(Refusal.PART_NOT_ITS_OWN)


@pytest.mark.parametrize("kind", ["kind-made-up", None])
def test_rule_22_a_draft_that_says_a_kind_of_change_is_refused(kind):
    assert "kind" not in DRAFT_PARTS
    assert read(reply(kind=kind)) == Refused(Refusal.PART_NOT_ITS_OWN)


@pytest.mark.parametrize(
    "dependency", [None, {"name": "dep-zq31", "old": "7.31.4-zq", "new": "8.0.0"}]
)
def test_rule_22_a_draft_that_names_a_dependency_is_refused(dependency):
    assert "dependency" not in DRAFT_PARTS
    assert "dependency" not in ASK
    assert read(reply(dependency=dependency)) == Refused(Refusal.PART_NOT_ITS_OWN)


@pytest.mark.parametrize(
    "settings",
    [
        [],
        [{"name": "PAGE_SIZE", "value": "50"}],
    ],
)
def test_rule_22_a_draft_that_holds_a_setting_s_value_is_refused(settings):
    assert "settings" not in DRAFT_PARTS
    assert "settings" not in ASK
    may_touch = [["a named setting", "PAGE_SIZE"]]
    assert read(reply(may_touch=may_touch, settings=settings)) == Refused(Refusal.PART_NOT_ITS_OWN)


def test_rule_22_every_version_a_draft_makes_holds_no_setting_s_value():
    answer = read(reply(may_touch=[["a named setting", "PAGE_SIZE"]]))
    assert type(answer) is Drafted
    assert answer.version.settings == ()


@pytest.mark.parametrize(
    "draft", [reply(), reply(may_touch=items(3)), reply(breaks_asked_for=["a"], follow_ups=["b"])]
)
def test_rule_22_every_version_a_draft_makes_holds_no_kind(draft):
    answer = read(draft)
    assert type(answer) is Drafted
    assert answer.version.kind is None


def test_rule_22_every_version_a_draft_makes_holds_no_dependency():
    answer = read(reply())
    assert type(answer) is Drafted
    assert answer.version.dependency is None


@pytest.mark.parametrize(("client", "member"), [(CLIENT, MEMBER), ("client-2", "member-9")])
def test_rule_22_the_version_holds_the_names_the_caller_gives(client, member):
    answer = read_draft(reply(), client=client, member=member, size_limit=3)
    assert type(answer) is Drafted
    assert (answer.version.client, answer.version.member) == (client, member)


@pytest.mark.parametrize("by", [ActorKind.PERSON_AT_THE_CLIENT, ActorKind.WARDEN, "a model", None])
def test_rule_22_only_a_model_or_a_module_calls_a_case(by):
    with pytest.raises(ValueError, match="a model or a module"):
        ToTheWarden(case=CaseForTheWarden.TOO_BIG, by=by)


@pytest.mark.parametrize("case", ["too big", None])
def test_rule_22_what_comes_to_the_warden_holds_a_case(case):
    with pytest.raises(ValueError, match="too big, too vague, or not offered"):
        ToTheWarden(case=case, by=ActorKind.MODEL)
