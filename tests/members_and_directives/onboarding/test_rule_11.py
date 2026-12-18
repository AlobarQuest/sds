"""Rule 11: the record names who acted. Onboarding's entry added by hand says it was done by hand,
and names the person who did it."""

from sds.members_and_directives.onboard_by_hand import ON_THE_RECORD
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.member_parts import HowOnboarded, Onboarded
from tests.members_and_directives.onboarding.conftest import NOW, PERSON


def test_rule_11_the_hand_added_onboarding_names_the_person_who_added_it(run, record):
    assert run() == ON_THE_RECORD
    *_, entry = record.entries(MemberName(client="client-a", name="app-a"))
    assert type(entry) is Onboarded
    assert entry.by == Actor(ActorKind.WARDEN, PERSON)
    assert (entry.how, entry.at) == (HowOnboarded.BY_HAND, NOW)
