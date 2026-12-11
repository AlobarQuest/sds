"""Work someone asked for that has ended is answered by the conveyor before `next_move` is asked,
so the acceptance's wait never sees it (#100 follow-up 2). Finished work stands at the last stage,
not at Verify: the last stage's line is what finishes it. Work cancelled or closed at Verify moves
on to Watch and report (D-148), and `next_move` isn't asked for that move either.
"""

import pytest

from sds.orchestrator import conveyor
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Stopped
from sds.orchestrator.stages import Stage


def ends(kind, by):
    def end(flow):
        assert flow.run().kind is StepKind.WAITING
        at_verify = {"work": flow.work, "stage": Stage.VERIFY, "round": 1}
        if kind is Stopped:
            entry = Stopped(**at_verify, by=by(flow), at=flow.now, reason="a stop")
        else:
            entry = kind(**at_verify, by=by(flow), at=flow.now)
        flow.record.add(entry)

    return end


def finishes(flow):
    assert flow.run_accepted().kind is StepKind.FINISHED


ENDED = {
    StepKind.STOPPED: ends(Stopped, lambda flow: flow.instance),
    StepKind.FINISHED: finishes,
}
MOVES_ON = {
    StepKind.CANCELLED: ends(Cancelled, lambda flow: flow.client),
    StepKind.CLOSED: ends(Closed, lambda flow: flow.warden),
}


def never_asked(*_):
    raise AssertionError("next_move was asked")


@pytest.mark.parametrize("kind", ENDED, ids=lambda kind: kind.name)
def test_ended_work_is_answered_before_next_move_is_asked(flow, monkeypatch, kind):
    ENDED[kind](flow)
    before = list(flow.record.kept)
    monkeypatch.setattr(conveyor, "next_move", never_asked)
    assert flow.step().kind is kind
    assert flow.record.kept == before


@pytest.mark.parametrize("kind", MOVES_ON, ids=lambda kind: kind.name)
def test_work_cancelled_or_closed_at_verify_moves_on_before_next_move_is_asked(
    flow, monkeypatch, kind
):
    MOVES_ON[kind](flow)
    monkeypatch.setattr(conveyor, "next_move", never_asked)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)


def test_work_that_waits_does_ask_next_move(flow, monkeypatch):
    """The control: the stand-in is the one the conveyor asks."""
    assert flow.run().kind is StepKind.WAITING
    monkeypatch.setattr(conveyor, "next_move", never_asked)
    with pytest.raises(AssertionError, match="next_move was asked"):
        flow.step()
