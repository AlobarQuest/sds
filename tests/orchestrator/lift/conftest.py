"""Held work and the Warden's lift of its hold (rule 36, HQ decision D-156): work someone asked
for, whose change Watch and report rolled back and held on the conveyor, in round 1, a login checker
that knows one token and names the Warden for it, and a way to send a lift.

The held work is made as `tests/orchestrator/watch_and_report/test_the_revert.py`'s is. The
checker and the token are `tests/orchestrator/close/conftest.py`'s, taken as they are.
"""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Lifted, Moved
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT

__all__ = ["checker", "token"]


@pytest.fixture
def held():
    """Work held at Watch and report, in round 1."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


@pytest.fixture
def flow(held):
    return held.flow


@pytest.fixture
def lift(flow, checker, token):
    """Send a lift of the flow's work's hold in round 1 to its record, with any of the record,
    the checker, the work's name, the time, or the round changed."""

    def sent(record=None, by=None, work=None, at=None, round=1):
        arrived = LiftArrival(
            work=flow.work if work is None else work,
            token=token,
            at=at or flow.now,
            round=round,
        )
        return lift_the_hold(record or flow.record, by or checker, arrived)

    return sent


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def lifts_of(flow):
    return flow.of(Lifted)


def moves_to(flow, stage, round):
    return [entry for entry in flow.of(Moved) if (entry.stage, entry.round) == (stage, round)]


def made_round_two(flow):
    return moves_to(flow, Stage.MAKE, 2)
