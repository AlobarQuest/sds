"""Which onboarding is in force (D-174): the last one the client approved and the Warden put in
force, whatever is proposed or refused after it."""

from dataclasses import replace

from sds.members_and_directives.readiness import AddedBy, Missing, ReadyFor, database_item
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberName
from sds.record.onboarding_in_force import (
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


def test_backups_is_on_only_when_onboarding_creates_every_database_it_lacks():
    proposed, _ = approval_of(replace(CORRECTED, databases=("db-1", "db-2")))
    first, second = (Missing(database_item(name), AddedBy.ONBOARDING) for name in ("db-1", "db-2"))
    outside = replace(second, added_by=AddedBy.OUTSIDE_SDS)
    both = replace(proposed, missing=tuple((ReadyFor.BACKUPS, item) for item in (first, second)))
    one = replace(proposed, missing=tuple((ReadyFor.BACKUPS, item) for item in (first, outside)))
    assert features_once_created(both) == (ReadyFor.UPDATE, ReadyFor.BACKUPS)
    assert features_once_created(one) == features_once_created(proposed) == (ReadyFor.UPDATE,)
    assert (created_by(both), created_by(one)) == ({"db-1", "db-2"}, {"db-1"})
