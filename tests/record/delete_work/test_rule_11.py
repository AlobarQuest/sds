"""Rule 11, deleting a work: the record names who deleted it, the Warden."""

from sds.orchestrator.actors import ActorKind
from sds.record.delete_work import PASSED
from sds.record.works_deleted import works_deleted_work


def test_rule_11_a_deletions_entry_names_the_warden(two_works, deleting):
    database, (work, _) = two_works
    assert deleting(database, work)[0] == PASSED
    [entry] = database.record().entries(works_deleted_work("client-a"))
    assert entry.by.kind is ActorKind.WARDEN
