"""Rule 12, its first half: a secret SDS makes for itself is one client's alone, so rotating one
client's changes that client's store and record, and nothing of another's. The two clients share
one Bitwarden here, and every write names the one project of the client whose secret it is, so a
write to the wrong project fails here.
`tests/landlord/test_rule_12.py` holds the same for a client's landlord credential."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import WhyRotate

both_ways = pytest.mark.parametrize(
    "which", [0, 1], ids=["the first client's", "the second client's"]
)


@both_ways
def test_rule_12_rotating_one_clients_secret_changes_only_its_store_and_record(two, which):
    rotated, other = two[which], two[1 - which]
    other.flow.report(WhyRotate.PAST_ITS_AGE)
    before = other.everything()
    secrets_before = len(rotated.sdk.held())
    rotated.flow.report(WhyRotate.EXPOSED)

    assert rotated.flow.run().kind is StepKind.FINISHED

    [(secret_id, _, value)] = rotated.stored()
    assert (secret_id, value) == (rotated.secret_id, rotated.new.reveal())
    assert rotated.change_manager.placed == rotated.new
    assert rotated.instance.accepted.opens(rotated.new)
    assert not rotated.instance.accepted.opens(rotated.old)
    assert other.everything() == before
    assert len(rotated.sdk.held()) == secrets_before


@both_ways
def test_rule_12_a_rotation_asks_bitwarden_for_nothing_of_another_clients(two, which):
    rotated, other = two[which], two[1 - which]
    rotated.flow.report(WhyRotate.EXPOSED)

    assert rotated.flow.run().kind is StepKind.FINISHED

    asked = [(name, repr((args, kwargs))) for name, args, kwargs in rotated.sdk.calls]
    assert {"create", "update", "delete"} <= {name for name, _ in asked}
    for _, given in asked:
        assert other.project_id not in given and other.secret_id not in given
    for name, args, _ in rotated.sdk.calls:
        if name in ("create", "update"):
            *_, projects = args
            assert [str(each) for each in projects] == [rotated.project_id], name
