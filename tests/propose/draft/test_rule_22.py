"""Rule 22 at Propose: nothing a model returns decides.

A model's flag is only a flag: it comes to the Warden, called by a model, and it builds nothing. The
client and the member come from the caller, never from the draft.
"""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import CaseForTheWarden
from sds.propose.draft import Drafted, Refusal, Refused, ToTheWarden, read_draft
from tests.propose.draft.conftest import CLIENT, MEMBER, flag, read, reply


@pytest.mark.parametrize("case", CaseForTheWarden)
def test_rule_22_a_flag_comes_to_the_warden_called_by_a_model_and_nothing_else(case):
    assert read(flag(case.value)) == ToTheWarden(case=case, by=ActorKind.MODEL)


@pytest.mark.parametrize("part", ["client", "member"])
def test_rule_22_a_draft_that_names_the_client_or_the_member_is_refused(part):
    assert read(reply(**{part: "someone-else"})) == Refused(Refusal.PART_NOT_ITS_OWN)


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
