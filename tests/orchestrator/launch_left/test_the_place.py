"""Where work stands says each launch left in its record, one for each round, wherever the work
stands now: the one home the alarm reads (D-165 A)."""

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import LaunchLeft, Moved, WhyLeft
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import START

WORK = "work-1"
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")


def moved(stage, round=1):
    return Moved(work=WORK, stage=stage, round=round, by=INSTANCE, at=START)


def left(round=1, why=WhyLeft.REFUSED):
    return LaunchLeft(work=WORK, stage=Stage.MAKE, round=round, by=INSTANCE, at=START, why=why)


def test_work_with_no_launch_left_says_none():
    place = where_it_stands(WORK, (moved(Stage.MAKE), moved(Stage.VERIFY)))
    assert place is not None
    assert place.launches_left == ()


def test_work_at_verify_still_says_the_launch_left_at_make():
    entries = (moved(Stage.MAKE), left(), moved(Stage.VERIFY))
    place = where_it_stands(WORK, entries)
    assert place is not None
    assert place.stage is Stage.VERIFY
    assert place.launches_left == (left(),)


def test_each_round_with_a_launch_left_is_said_in_round_order():
    second = left(2, WhyLeft.COULDNT_CHECK)
    entries = (moved(Stage.MAKE), left(), moved(Stage.MAKE, 2), second, moved(Stage.VERIFY, 2))
    place = where_it_stands(WORK, entries)
    assert place is not None
    assert place.launches_left == (left(), second)
