"""A round rebuilt because the default branch moved, in which Make's and Verify's lines each say
nothing was needed: the work ends, and the record shows the change was already on the default
branch.

Make for a change's rebuild isn't built, so a scripted Make stands in: it says "nothing was needed"
and keeps no `Made`.
Release fails saying the default branch moved in each round before the last.
"""

from sds.orchestrator.entries import (
    Accepted,
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    Outcome,
    StageLine,
)
from sds.orchestrator.kind_of_work import REBUILT_CHANGE, Door, RebuiltChange
from sds.orchestrator.next_move import ALREADY_ON_DEFAULT_BRANCH
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import MOVED
from tests.orchestrator.not_accepted.conftest import LATER, something_happened

DOORS = [Door.SOMEONE_ASKED, Door.SOMETHING_HAPPENED]
ACCEPTANCES = (Accepted, AcceptedAsTheSameChange, AcceptedByCheck)


def already_on_default_branch(round):
    """The cause the ending lines give."""
    return ALREADY_ON_DEFAULT_BRANCH.format(round=round)


def ended(round):
    return f"nothing was needed, because {already_on_default_branch(round)}"


def through_the_door(flow, door):
    if door is Door.SOMETHING_HAPPENED:
        something_happened(flow)
    return flow


def nothing_left_in(flow, door, last=2):
    """Release fails saying the default branch moved in each round before `last`; in `last`, Make
    and Verify each say nothing was needed. A rebuilt round before it has the same change, which
    SDS accepts: by the same-change check for work someone asked for, by its check otherwise.
    Watch and report's own stage is joined, so the line the work gets there is the stage's."""
    through_the_door(flow, door)
    flow.join_watch_and_report()

    def make(given):
        if given.round == last:
            return Returned(Outcome.NOTHING_NEEDED, "nothing was left to change")
        return Returned(Outcome.DONE, "made")

    def verify(given):
        if given.round == last:
            return Returned(Outcome.NOTHING_NEEDED, "nothing was made")
        if given.round == 1 or door is Door.SOMETHING_HAPPENED:
            return Returned(Outcome.DONE, "verified")
        the_same = REBUILT_CHANGE.said(RebuiltChange.THE_SAME)
        return Returned(Outcome.DONE, "verified", facts=(the_same,))

    def release(given):
        if given.round < last:
            return Returned(Outcome.FAILED, "the default branch moved", facts=(MOVED,))
        return Returned(Outcome.DONE, "released")

    flow.stages[Stage.MAKE].script = make
    flow.stages[Stage.VERIFY].script = verify
    flow.stages[Stage.RELEASE].script = release
    return flow


def acceptances_in(flow, round):
    kept = flow.record.kept
    return [entry for entry in kept if isinstance(entry, ACCEPTANCES) and entry.round == round]


def later_lines(flow, round):
    """Release's and Watch and report's lines in `round`, as (stage, outcome, line)."""
    return [
        (line.stage, line.outcome, line.line)
        for line in flow.of(StageLine)
        if line.stage in LATER and line.round == round
    ]
