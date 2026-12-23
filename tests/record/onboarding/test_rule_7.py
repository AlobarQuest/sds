"""Rule 7: only the client approves the client's work. The answer to an onboarding is only ever a
person at the client's, and onboarding's entry isn't recorded before their approval (D-174)."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer
from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberName
from sds.record.onboarding_in_force import correction_in_force
from sds.record.samples import NOON, WARDEN, approval_of, onboarded, onboarding_approved
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")
CORRECTED = replace(onboarded(MEMBER), databases=("database-resource-1",))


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


def test_rule_7_a_correction_isnt_in_force_before_the_clients_approval_or_after_their_refusal():
    proposed, approval = approval_of(CORRECTED)
    fact = correction_in_force(proposed, WARDEN, NOON)
    for answers in ((), (replace(approval, answer=Answer.REFUSE),)):
        record = InMemoryMemberRecord()
        for entry in (*onboarding_approved(MEMBER), onboarded(MEMBER), proposed, *answers):
            record.add(entry)
        with pytest.raises(RefusedOnboardingError):
            record.add(fact)
    record = InMemoryMemberRecord()
    for entry in (*onboarding_approved(MEMBER), onboarded(MEMBER), proposed, approval, fact):
        record.add(entry)
    assert record.entries(MEMBER)[-1] == fact


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.WARDEN])
def test_rule_7_only_the_warden_puts_an_approved_correction_in_force(kind):
    record = InMemoryMemberRecord()
    proposed, approval = approval_of(CORRECTED)
    for entry in (*onboarding_approved(MEMBER), onboarded(MEMBER), proposed, approval):
        record.add(entry)
    with pytest.raises(RefusedOnboardingError):
        record.add(correction_in_force(proposed, Actor(kind, "someone-made-up"), NOON))
