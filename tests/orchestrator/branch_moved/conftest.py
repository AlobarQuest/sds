"""Work whose default branch moved after Verify: Release's failed line says so, and the work goes
round again, to Make in the next round. These tests exercise the orchestrator's side (the move, the
count, the acceptance, and the contract) apart from Release's stage, so its lines are built by hand
here, and on the conveyor a scripted Release says it."""

from sds.orchestrator.entries import Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, Approval, Door, WhyReleaseFailed
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

MOVED = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)
UNREADABLE = (WHY_RELEASE_FAILED.name, "a made-up reason")
# The facts of a failed Release line that doesn't say the branch moved.
NOT_SAID = {"no fact": (), "an unreadable value": (UNREADABLE,), "said twice": (MOVED, MOVED)}


def line(flow, stage=Stage.RELEASE, round=1, outcome=Outcome.FAILED, facts=(MOVED,)):
    return StageLine(
        work=flow.work,
        stage=stage,
        round=round,
        by=flow.instance,
        at=flow.start,
        outcome=outcome,
        line="a made-up line",
        facts=facts,
    )


def moved(flow, stage, round):
    return Moved(work=flow.work, stage=stage, round=round, by=flow.instance, at=flow.start)


def place_at(flow, stage, round=1, **changes):
    """Work someone asked for, that the client approved, with a candidate made."""
    values = {
        "work": flow.work,
        "stage": stage,
        "round": round,
        "arrived_at": flow.start,
        "decided": Outcome.DONE,
        "made": Outcome.DONE,
        "door": Door.SOMEONE_ASKED,
        "approved_by": Approval.THE_CLIENT,
    }
    return Place(**(values | changes))


def stands(flow, entries) -> Place:
    """Where the work stands in `entries`, which hold a move."""
    place = where_it_stands(flow.work, entries)
    assert place is not None
    return place


def release_fails_once_with_the_fact(flow):
    """Release fails in round 1 saying the default branch moved, and is done after that."""

    def script(given):
        if given.round == 1:
            return Returned(Outcome.FAILED, "the default branch moved", facts=(MOVED,))
        return Returned(Outcome.DONE, "released")

    flow.stages[Stage.RELEASE].script = script
