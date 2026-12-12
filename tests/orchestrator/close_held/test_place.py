"""Held and not lifted, where the work stands (rule 36, HQ decision D-156): the `Held` at Watch and
report in this round, with no `Lifted` there. The hold ends at the lift, and a later round holds
neither until it's held again."""

from datetime import UTC, datetime

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Held, Lifted, Moved
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import ORDER, Stage

WORK = "work-1"
AT = datetime(2026, 12, 12, 12, tzinfo=UTC)
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")


def moves(round, first=Stage.INTAKE, last=Stage.WATCH_AND_REPORT):
    stages = ORDER[ORDER.index(first) : ORDER.index(last) + 1]
    return [Moved(work=WORK, stage=stage, round=round, by=INSTANCE, at=AT) for stage in stages]


def held(round):
    return Held(
        work=WORK, stage=Stage.WATCH_AND_REPORT, round=round, by=INSTANCE, at=AT, commit="3" * 40
    )


def lifted(round):
    return Lifted(work=WORK, stage=Stage.WATCH_AND_REPORT, round=round, by=WARDEN, at=AT)


HELD_ONCE = [*moves(1), held(1)]
LIFTED = [*HELD_ONCE, lifted(1)]


@pytest.mark.parametrize(
    ("entries", "unlifted"),
    [
        (moves(1), False),
        (HELD_ONCE, True),
        (LIFTED, False),
        ([*LIFTED, *moves(2, Stage.MAKE, Stage.MAKE)], False),
        ([*LIFTED, *moves(2, Stage.MAKE)], False),
        ([*LIFTED, *moves(2, Stage.MAKE), held(2)], True),
    ],
    ids=[
        "never held",
        "held",
        "held and lifted",
        "a later round after the lift, at Make",
        "a later round after the lift, at Watch and report",
        "held again in the later round",
    ],
)
def test_held_unlifted_is_the_hold_where_the_work_stands_with_no_lift(entries, unlifted):
    place = where_it_stands(WORK, entries)
    assert place is not None
    assert place.held_unlifted is (place.held if unlifted else None)
