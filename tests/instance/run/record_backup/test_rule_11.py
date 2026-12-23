"""Rule 11, for the record's backup: its entry names the instance, and no one else's can be made."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.stages import Stage
from sds.record.record_backups import RecordBackedUp
from sds.record.samples import every_kind
from tests.instance.run.record_backup.conftest import INSTANCE

[SAMPLE] = [entry for entry in every_kind("any") if type(entry) is RecordBackedUp]


def test_rule_11_a_good_night_names_the_instance_and_what_was_stored(
    a_lane, clock, record, backups
):
    a_lane().report(clock())
    [entry] = record.kept
    [stored] = backups.dumped.values()
    assert entry.by == INSTANCE
    assert (entry.time, entry.size, entry.sha256.sha256) == (
        stored.time,
        stored.size,
        stored.sha256,
    )


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_rule_11_no_one_but_an_instance_enters_a_good_night(kind):
    with pytest.raises(ValueError):
        RecordBackedUp(
            work=SAMPLE.work,
            stage=Stage.INTAKE,
            round=1,
            by=Actor(kind, "someone"),
            at=SAMPLE.at,
            night=SAMPLE.night,
            time=SAMPLE.time,
            size=SAMPLE.size,
            sha256=SAMPLE.sha256,
        )
