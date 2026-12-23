"""Which onboarding is in force (D-174): the last one the client approved and the Warden put in
force, whatever is proposed or refused after it."""

from dataclasses import replace

from sds.members_and_directives.readiness import (
    AddedBy,
    Missing,
    ReadyFor,
    database_item,
    existing_item,
)
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberName
from sds.record.member_parts import HowOnboarded
from sds.record.onboarding_in_force import (
    InForce,
    correction_in_force,
    created_by,
    features_once_created,
    in_force,
)
from sds.record.samples import NOON, WARDEN, approval_of, onboarded, onboarding_approved
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")
CORRECTED = replace(onboarded(MEMBER), databases=("database-resource-1",))


def test_no_onboarding_is_in_force_before_onboardings_entry(member_record, member):
    for entry in onboarding_approved(member):
        member_record.add(entry)
        assert in_force(member_record.entries(member)) is None


def test_a_correction_is_in_force_once_its_fact_is_there_and_not_before(member_record, member):
    first = onboarded(member)
    corrected = replace(first, databases=("database-resource-1",))
    for entry in (*onboarding_approved(member), first):
        member_record.add(entry)
    proposed, approval = approval_of(corrected)
    for entry in (proposed, approval):
        member_record.add(entry)
        force = in_force(member_record.entries(member))
        assert force is not None and force.onboarded == first
    fact = correction_in_force(proposed, WARDEN, NOON)
    member_record.add(fact)
    member_record.add(fact)
    force = in_force(member_record.entries(member))
    assert force is not None and force.proposed == proposed
    assert force.onboarded == replace(corrected, features=(ReadyFor.UPDATE,))


def test_a_correction_refused_leaves_the_one_in_force():
    record = InMemoryMemberRecord()
    proposed, approval = approval_of(CORRECTED)
    refusal = replace(approval, answer=Answer.REFUSE)
    for entry in (*onboarding_approved(MEMBER), onboarded(MEMBER), proposed, refusal):
        record.add(entry)
    force = in_force(record.entries(MEMBER))
    assert force is not None and force.onboarded == onboarded(MEMBER)


def lacking(first, second):
    """An onboarding of two databases, which lacks for Backups what's given of each."""
    proposed, _ = approval_of(replace(CORRECTED, databases=("db-1", "db-2")))
    return replace(proposed, missing=((ReadyFor.BACKUPS, first), (ReadyFor.BACKUPS, second)))


def created(name):
    return Missing(database_item(name), AddedBy.ONBOARDING)


def exists(name):
    return Missing(existing_item(database_item(name)), AddedBy.OUTSIDE_SDS)


def test_backups_is_on_when_at_least_one_database_is_ready():
    both = lacking(created("db-1"), created("db-2"))
    one = lacking(created("db-1"), exists("db-2"))
    neither = lacking(exists("db-1"), exists("db-2"))
    assert features_once_created(both) == (ReadyFor.UPDATE, ReadyFor.BACKUPS)
    assert features_once_created(one) == (ReadyFor.UPDATE, ReadyFor.BACKUPS)
    assert features_once_created(neither) == (ReadyFor.UPDATE,)
    assert (created_by(both), created_by(one)) == ({"db-1", "db-2"}, {"db-1"})


def test_what_is_off_and_which_databases_arent_ready_are_the_onboardings_in_force():
    one = lacking(created("db-1"), exists("db-2"))
    entry = replace(CORRECTED, databases=("db-1", "db-2"))
    force = InForce(entry, one)
    assert force.off == (ReadyFor.DEPLOY, ReadyFor.BACKUPS, ReadyFor.MIGRATIONS)
    assert force.databases_not_ready == ("db-2",)


def test_a_member_onboarded_by_hand_has_nothing_off():
    by_hand = InForce(replace(CORRECTED, how=HowOnboarded.BY_HAND, features=()), None)
    assert (by_hand.off, by_hand.databases_not_ready) == ((), ())
    assert by_hand.not_deployed_yet is False
