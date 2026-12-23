"""Rule 28, for a rotation that's interrupted: a restart, a retry, and a later round each only add
to the record, which keeps every try of the switch and its reply."""

from sds.orchestrator.entries import Retried
from tests.instance.run.rotation_finishes.conftest import MAIN


def test_rule_28_finishing_a_rotation_only_adds_to_its_record(rotating, record):
    rotating.refused = {MAIN}
    rotating.passes(until=lambda: len(rotating.switches()) == 3)
    before = list(record.kept)

    rotating.restart()
    assert record.kept == before
    rotating.refused = set()
    rotating.lose_the_temporary()
    rotating.retry()
    assert rotating.passes()

    assert record.kept[: len(before)] == before
    assert len(rotating.of(Retried)) == 1
    names = [(each.round, each.name) for each in rotating.switches()]
    assert len(names) == len(set(names)) == 5
