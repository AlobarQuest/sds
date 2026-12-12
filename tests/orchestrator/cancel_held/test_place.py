"""Where held work stands for the client's cancel (HQ decision D-156): Release has started once the
work moves into Release in a round after its last held round, or anywhere in the record for work
never held. A cancel counts, and is where the work stands's `cancelled`, by the same reading."""

from datetime import UTC, datetime

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Cancelled, Closed, Held, Lifted, Moved
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import ORDER, Stage

WORK = "work-1"
AT = datetime(2026, 12, 12, 12, tzinfo=UTC)
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
REVERT = "3" * 40


def moves(round, first=Stage.INTAKE, last=Stage.WATCH_AND_REPORT):
    stages = ORDER[ORDER.index(first) : ORDER.index(last) + 1]
    return [Moved(work=WORK, stage=stage, round=round, by=INSTANCE, at=AT) for stage in stages]


def held(round):
    return Held(
        work=WORK, stage=Stage.WATCH_AND_REPORT, round=round, by=INSTANCE, at=AT, commit=REVERT
    )


def lifted(round):
    return Lifted(work=WORK, stage=Stage.WATCH_AND_REPORT, round=round, by=WARDEN, at=AT)


def cancelled(stage, round):
    return Cancelled(work=WORK, stage=stage, round=round, by=CLIENT, at=AT)


def place(entries):
    found = where_it_stands(WORK, entries)
    assert found is not None
    return found


def held_once():
    return [*moves(1), held(1)]


def lifted_to(stage):
    return [*held_once(), lifted(1), *moves(2, Stage.MAKE, stage)]


def held_twice():
    return [*lifted_to(Stage.WATCH_AND_REPORT), held(2)]


@pytest.mark.parametrize(
    ("entries", "started"),
    [
        (moves(1, last=Stage.VERIFY), False),
        (moves(1, last=Stage.RELEASE), True),
        (moves(1), True),
        (held_once(), False),
        ([*held_once(), lifted(1)], False),
        (lifted_to(Stage.MAKE), False),
        (lifted_to(Stage.VERIFY), False),
        (lifted_to(Stage.RELEASE), True),
        (lifted_to(Stage.WATCH_AND_REPORT), True),
        (held_twice(), False),
        ([*held_twice(), lifted(2), *moves(3, Stage.MAKE, Stage.VERIFY)], False),
        ([*held_twice(), lifted(2), *moves(3, Stage.MAKE, Stage.RELEASE)], True),
    ],
    ids=[
        "never held, at Verify",
        "never held, at Release",
        "never held, at Watch and report",
        "held, not lifted",
        "held and lifted, before the move to Make",
        "held and lifted, at Make of the new round",
        "held and lifted, at Verify of the new round",
        "held and lifted, at Release of the new round",
        "held and lifted, at Watch and report of the new round",
        "held in rounds 1 and 2, not lifted in round 2",
        "held in rounds 1 and 2, lifted, at Verify of round 3",
        "held in rounds 1 and 2, lifted, at Release of round 3",
    ],
)
def test_release_has_started_once_the_work_moves_into_release_after_its_last_hold(entries, started):
    assert place(entries).release_started is started


def test_a_cancel_of_work_never_held_after_its_move_to_release_doesnt_count():
    late = cancelled(Stage.VERIFY, 1)
    assert place([*moves(1, last=Stage.RELEASE), late]).ended is None


def test_a_cancel_of_work_never_held_before_its_move_to_release_counts():
    cancel = cancelled(Stage.VERIFY, 1)
    entries = [*moves(1, last=Stage.VERIFY), cancel, *moves(1, Stage.RELEASE, Stage.RELEASE)]
    assert place(entries).ended is cancel


def test_a_cancel_from_the_hold_counts():
    cancel = cancelled(Stage.WATCH_AND_REPORT, 1)
    found = place([*held_once(), cancel])
    assert found.ended is cancel
    assert found.cancelled is cancel


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY])
def test_a_cancel_after_the_lift_before_the_retrys_release_counts(stage):
    cancel = cancelled(stage, 2)
    assert place([*lifted_to(stage), cancel]).ended is cancel


def test_a_cancel_after_the_retrys_release_started_doesnt_count():
    late = cancelled(Stage.VERIFY, 2)
    assert place([*lifted_to(Stage.RELEASE), late]).ended is None


def test_a_cancel_from_the_second_hold_counts():
    cancel = cancelled(Stage.WATCH_AND_REPORT, 2)
    assert place([*held_twice(), cancel]).ended is cancel


def test_a_cancel_that_lost_the_race_to_release_has_no_effect_and_one_from_the_hold_counts():
    lost = cancelled(Stage.VERIFY, 1)
    cancel = cancelled(Stage.WATCH_AND_REPORT, 1)
    entries = [*moves(1, last=Stage.RELEASE), lost, *moves(1, Stage.WATCH_AND_REPORT), held(1)]
    assert place(entries).ended is None
    assert place([*entries, cancel]).ended is cancel


def test_a_cancel_from_the_hold_after_the_wardens_close_has_no_effect():
    close = Closed(work=WORK, stage=Stage.WATCH_AND_REPORT, round=1, by=WARDEN, at=AT)
    found = place([*held_once(), close, cancelled(Stage.WATCH_AND_REPORT, 1)])
    assert found.ended is close
    assert found.cancelled is None
