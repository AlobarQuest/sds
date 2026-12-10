"""A rebuilt round of work someone asked for, whose Verify line says whether the change is the
same as the round the client accepted (D-136, D-139), and what follows it.

Two flows set it up. `Rebuilding` (`tests/orchestrator/verify/rebuilt/conftest.py`) runs Verify's
own stage, so its line says the module's answer. `scripted_rebuild` scripts Verify instead, for the
tests that need only the line: Release fails in round 1 saying the default branch moved, and
Verify's line in round 2 says `said`, or no fact for None.
"""

import pytest

from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.kind_of_work import REBUILT_CHANGE, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import release_fails_once_with_the_fact
from tests.orchestrator.verify.rebuilt.conftest import SECOND, THIRD, Rebuilding

# The most steps from Release's failed line in round 1 to Verify's line in round 2.
STEPS_TO_THE_LINE = 20


def verify_line_in(flow, round):
    return next(
        (
            entry
            for entry in flow.of(StageLine)
            if (entry.stage, entry.round) == (Stage.VERIFY, round)
        ),
        None,
    )


def scripted_rebuild(flow, said):
    """Step until Verify has its line in round 2, with the client's acceptance of round 1. The work
    then stands at Verify in round 2, and nothing has read the line."""
    release_fails_once_with_the_fact(flow)

    def verify(given):
        facts = () if given.round == 1 or said is None else (REBUILT_CHANGE.said(said),)
        return Returned(Outcome.DONE, "verified", facts=facts)

    flow.stages[Stage.VERIFY].script = verify
    flow.run_to(Stage.RELEASE)
    for _ in range(STEPS_TO_THE_LINE):
        if verify_line_in(flow, 2) is not None:
            return flow
        flow.step()
    raise AssertionError("Verify never had its line in round 2")


def rebuilt_to_its_line(rebuilding, compared, made_candidate=SECOND):
    """Round 1 accepted by the client, and round 2 verified by Verify's own stage, with the module
    answering `compared`."""
    rebuilding.compared = compared
    rebuilding.verified()
    rebuilding.rebuild(made_candidate)
    rebuilding.to_the_comparison()
    rebuilding.through_the_comparison()
    return rebuilding.flow


def chain_to_its_line(rebuilding, compared):
    """Round 1 accepted by the client, round 2 accepted by SDS as the same change, and round 3
    verified by Verify's own stage, with the module answering `compared`."""
    rebuilt_to_its_line(rebuilding, compared)
    rebuilding.rebuild(THIRD, accepted="SDS")
    rebuilding.to_the_comparison()
    rebuilding.through_the_comparison()
    return rebuilding.flow


@pytest.fixture
def rebuilding(flow):
    """Work a person at the client asked for."""
    return Rebuilding(flow, Door.SOMEONE_ASKED)
