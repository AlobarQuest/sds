"""Rule 31: an approval is proven, and tied to the fingerprint of the exact thing approved. The
onboarding command never answers for the client, asks for no create of the member's app or database
until the client has approved the onboarding proposed last, and records nothing as onboarded
before that."""

from dataclasses import replace

from sds.members_and_directives.onboard import Step
from sds.orchestrator.actors import ActorKind
from sds.record.member_parts import Onboarded
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.onboarding.conftest import (
    FOOTPRINT,
    MEMBER,
    MOVED,
    WITH_ANOTHER_DATABASE,
    answer,
)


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


def test_rule_31_the_first_approval_never_approves_a_correction(run, onboarded, record, landlord):
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    assert run(WITH_ANOTHER_DATABASE).step is Step.AWAITING
    assert landlord.asked == []


def test_rule_31_an_approval_of_one_correction_puts_no_other_in_force(
    run, onboarded, record, landlord
):
    kept = in_force(record.entries(MEMBER))
    run(MOVED)
    answer(record)
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    assert run(WITH_ANOTHER_DATABASE).step is Step.AWAITING
    assert landlord.asked == []
    assert in_force(record.entries(MEMBER)) == kept


def test_rule_31_an_app_is_created_only_as_the_client_approved_it(run, record, landlord):
    """Its branch, port, and limits are part of the exact thing approved."""
    run()
    answer(record)
    landlord.asked.clear()
    assert run(FOOTPRINT.replace("port = 3000", "port = 3001")).step is Step.PROPOSED
    assert [kind for kind, _ in landlord.asked] == ["change manager"]


def test_rule_31_an_approval_that_doesnt_say_what_its_app_is_creates_nothing(run, record, landlord):
    """One written before what's created was: the client approved a name alone."""
    run()
    record.kept[-1] = replace(record.kept[-1], creates=None, unread=None, replaces=None)
    answer(record)
    landlord.asked.clear()
    assert run().step is Step.PROPOSED
    assert [kind for kind, _ in landlord.asked] == ["change manager"]


def test_rule_31_a_correction_back_to_an_earlier_onboarding_takes_an_approval_of_its_own(
    run, onboarded, record
):
    run(MOVED)
    answer(record)
    run(MOVED)
    assert run().step is Step.PROPOSED
    kept = in_force(record.entries(MEMBER))
    assert run().step is Step.AWAITING
    assert in_force(record.entries(MEMBER)) == kept
