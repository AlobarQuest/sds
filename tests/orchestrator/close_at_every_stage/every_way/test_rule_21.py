"""Every way work can stand unfinished, at every stage where it can, and that the Warden can close
it (rule 21).

`ANSWERS` says, for each kind of step the conveyor gives, which `WAYS` stand for work left there, so
a new kind fails here until it has an answer; a new stage, or a new stage where work is stuck, is
taken from the code's own lists. `NOT_YET` names the ways whose close is read and not added yet,
since the last release can't read it (rule 29): each comes off when its close is turned on, and one
that's closable while it's listed fails.
"""

from datetime import timedelta

import pytest

from sds.instance.web.may_do import TheWardenMay
from sds.instance.web.wire import CLOSE
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import FROM_MAKE, STUCK_AT, Closed, Lifted
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import (
    arrival,
    came_to_the_warden,
    checker,
    close,
    token,
)
from tests.orchestrator.ended_after_make.conftest import ENDED_AT, close_at, ended_at
from tests.orchestrator.ended_then_stopped.conftest import place_of, stop
from tests.orchestrator.lift.conftest import held_work
from tests.orchestrator.stuck import conftest as at_release
from tests.orchestrator.stuck_at_make import conftest as at_make
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import DEPLOY_REFUSED

__all__ = ["arrival", "checker", "close", "token"]

PAST = timedelta(hours=1, seconds=1)
LATE_AT = Stage.WATCH_AND_REPORT


def stopped(stage):
    watching = Watching()
    stop(watching.run_to(stage))
    return watching


def late(stage):
    watching = Watching()
    watching.run_to(stage).now += PAST
    return watching


def stuck(stage):
    if stage is Stage.WATCH_AND_REPORT:
        watching = Watching(deployed=True).fails_and_goes_back()
        watching.deploys = [DEPLOY_REFUSED]
    else:
        watching = Watching()
        flow = watching.run_to(stage)
        if stage is Stage.MAKE:
            at_make.add_reply(flow)
            flow.record.add(at_make.stuck_entry(flow))
        else:
            assert stage is Stage.RELEASE
            at_release.add_refusal(flow)
            flow.record.add(at_release.stuck_entry(flow))
    assert watching.run().kind is StepKind.STUCK
    return watching


def came(stage):
    watching = Watching()
    came_to_the_warden(watching.flow)
    assert place_of(watching.flow).stage is stage
    return watching


def held(stage):
    watching = held_work()
    assert place_of(watching.flow).stage is stage
    return watching


def ended_then_stopped(how):
    def made(stage):
        watching = close_there(stage) if stage is LATE_AT else ended_at(stage, how)
        stop(watching.flow)
        return watching

    return made


def ended_then_late(how):
    def made(stage):
        if how == "closed":
            watching = close_there(stage)
        else:
            watching = ended_at(Stage.VERIFY, how)
            watching.run_to(stage)
        watching.flow.now += PAST
        return watching

    return made


def close_there(stage):
    watching = Watching()
    close_at(watching.run_to(stage), stage)
    return watching


# How each way is made, and the stages where work can stand so.
WAYS = {
    "stopped": (stopped, tuple(Stage)),
    "late": (late, tuple(Stage)),
    "stuck": (stuck, tuple(STUCK_AT)),
    "came to the Warden": (came, (Stage.PROPOSE,)),
    "held": (held, (Stage.WATCH_AND_REPORT,)),
    "closed, then stopped": (ended_then_stopped("closed"), FROM_MAKE),
    "cancelled, then stopped": (
        ended_then_stopped("cancelled"),
        tuple(stage for stage, how in ENDED_AT if how == "cancelled"),
    ),
    "closed, then late": (ended_then_late("closed"), (LATE_AT,)),
    "cancelled, then late": (ended_then_late("cancelled"), (LATE_AT,)),
}

# Ways whose close is read and refused until the last release reads it too (rule 29).
NOT_YET = {
    ("closed, then stopped", Stage.MAKE),
    ("closed, then stopped", Stage.VERIFY),
    ("closed, then stopped", Stage.RELEASE),
    ("cancelled, then stopped", Stage.MAKE),
    ("cancelled, then stopped", Stage.VERIFY),
    ("closed, then late", LATE_AT),
    ("cancelled, then late", LATE_AT),
}

GOES_ON = "a later step goes on by itself, and past its limit it's late"
OVER = "the work is over, or was ended before Make, where nothing is left to end"
ANSWERS = {
    StepKind.MOVED: GOES_ON,
    StepKind.RAN: GOES_ON,
    StepKind.REPLIED: GOES_ON,
    StepKind.EXPIRED: GOES_ON,
    StepKind.WAITING: ("late", "closed, then late", "cancelled, then late"),
    StepKind.HELD: ("late", "closed, then late", "cancelled, then late"),
    StepKind.REFUSED: ("late", "closed, then late", "cancelled, then late"),
    StepKind.STOPPED: ("stopped", "closed, then stopped", "cancelled, then stopped"),
    StepKind.STUCK: ("stuck",),
    StepKind.CAME_TO_THE_WARDEN: ("came to the Warden",),
    StepKind.CHANGE_HELD: ("held",),
    StepKind.CANCELLED: OVER,
    StepKind.CLOSED: OVER,
    StepKind.FINISHED: OVER,
}

EACH = [(way, stage) for way, (_, stages) in WAYS.items() for stage in stages]


def test_rule_21_every_kind_of_step_has_an_answer_for_work_left_there():
    assert set(ANSWERS) == set(StepKind)
    named = {way for ways in ANSWERS.values() if isinstance(ways, tuple) for way in ways}
    assert named == set(WAYS)
    assert set(EACH) >= NOT_YET


@pytest.mark.parametrize(
    ("way", "stage"), EACH, ids=[f"{way} at {stage.value}" for way, stage in EACH]
)
def test_rule_21_the_warden_closes_work_left_unfinished_in_every_way(way, stage, close, arrival):
    make, _ = WAYS[way]
    watching = make(stage)
    flow = watching.flow
    assert place_of(flow).stage is stage
    may = TheWardenMay(flow.limits, lambda: flow.now, draft_tries=flow.draft_tries)
    offered = CLOSE in may(place_of(flow), flow.record.entries(flow.work))
    before = list(flow.record.kept)

    answer = close(arrival(work=flow.work, at=flow.now), record=flow.record)

    if (way, stage) in NOT_YET:
        assert not offered
        assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.CANT_CLOSE)
        assert flow.record.kept == before
        return
    assert offered
    assert answer == STORED
    assert isinstance(flow.record.kept[-1], Closed)
    if way == "held":
        # Held work ends once the Warden lifts its hold (D-156).
        flow.record.add(Lifted(work=flow.work, stage=stage, round=1, by=flow.warden, at=flow.now))
    assert watching.run().kind in (StepKind.CLOSED, StepKind.FINISHED)
    assert place_of(flow).at_its_end
