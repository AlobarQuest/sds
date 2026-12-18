"""Rule 7: only the client approves the client's work. The answer to an onboarding is only ever a
person at the client's, and onboarding's entry isn't recorded before their approval (D-174)."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer
from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberName
from sds.record.samples import onboarded, onboarding_approved
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")


@pytest.mark.parametrize(
    "kind", [kind for kind in ActorKind if kind is not ActorKind.PERSON_AT_THE_CLIENT]
)
def test_rule_7_no_one_but_a_person_at_the_client_answers_an_onboarding(kind):
    _, approval = onboarding_approved(MEMBER)
    with pytest.raises(ValueError):
        replace(approval, by=Actor(kind, "someone-made-up"))


def test_rule_7_onboarding_isnt_recorded_before_the_clients_approval():
    record = InMemoryMemberRecord()
    proposed, approval = onboarding_approved(MEMBER)
    record.add(proposed)
    with pytest.raises(RefusedOnboardingError):
        record.add(onboarded(MEMBER))
    assert record.entries(MEMBER) == (proposed,)
    record.add(approval)
    record.add(onboarded(MEMBER))
    assert record.entries(MEMBER) == (proposed, approval, onboarded(MEMBER))


def test_rule_7_a_refused_onboarding_isnt_recorded():
    record = InMemoryMemberRecord()
    proposed, approval = onboarding_approved(MEMBER)
    record.add(proposed)
    record.add(replace(approval, answer=Answer.REFUSE))
    with pytest.raises(RefusedOnboardingError):
        record.add(onboarded(MEMBER))
