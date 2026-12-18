"""Rule 31: an approval is proven, and tied to the fingerprint of the exact thing approved. The
onboarding command never answers for the client, asks for no create of the member's app or database
until the client has approved the onboarding proposed last, and records nothing as onboarded
before that."""

from sds.members_and_directives.onboard import Step
from sds.orchestrator.actors import ActorKind
from sds.record.member_parts import Onboarded
from tests.members_and_directives.onboarding.conftest import FOOTPRINT, MEMBER, answer


def test_rule_31_nothing_is_created_or_onboarded_before_the_clients_approval(run, record, landlord):
    run()
    run()
    assert [kind for kind, _ in landlord.asked] == ["change manager"]
    assert all(entry.by.kind is ActorKind.WARDEN for entry in record.entries(MEMBER))
    assert Onboarded not in [type(entry) for entry in record.entries(MEMBER)]


def test_rule_31_an_approval_of_an_earlier_proposal_onboards_nothing(run, record, landlord):
    run()
    answer(record)
    changed = FOOTPRINT.replace('"build"]', '"lint"]')
    assert run(changed).step is Step.PROPOSED
    landlord.asked.clear()
    assert run(changed).step is Step.AWAITING
    assert landlord.asked == []
    assert Onboarded not in [type(entry) for entry in record.entries(MEMBER)]
