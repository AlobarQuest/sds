"""Rule 36 at Propose: a standing hold on a member's dependency update holds the update too. New
work for the same dependency, by its exact name, and the same new version, by SemVer precedence,
on that member ends at Propose (D-156, D-159). A later version, an earlier pre-release, another
dependency, or another member's hold isn't held; a lifted hold ends nothing; a hold on work closed
or cancelled still ends it."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Proposed, StageLine
from sds.orchestrator.kind_of_work import WHY_PROPOSE_ENDS_THE_WORK, WhyProposeEndsTheWork
from sds.orchestrator.stages import Stage
from tests.orchestrator.held_updates.conftest import cancelled, closed, lifted
from tests.orchestrator.propose.fact.held.conftest import (
    ANOTHER_MEMBER_NAME,
    EARLIER,
    HELD,
    hold,
    own,
    updating_to,
)

HELD_LINE = (WHY_PROPOSE_ENDS_THE_WORK.said(WhyProposeEndsTheWork.THE_UPDATE_IS_HELD),)


def ends_at_propose(flow):
    """Whether the step gave Propose a line that says the update is held, and kept no version."""
    step = flow.step()
    lines = [entry for entry in own(flow, StageLine) if entry.stage is Stage.PROPOSE]
    if own(flow, Proposed):
        assert (step.kind, lines) == (StepKind.RAN, [])
        return False
    [line] = lines
    assert (step.kind, line.outcome, line.facts) == (
        StepKind.RAN,
        Outcome.NOTHING_NEEDED,
        HELD_LINE,
    )
    return True


@pytest.mark.parametrize("new", [HELD, f"{HELD}+build2"], ids=["the same", "only the build"])
def test_rule_36_new_work_for_the_held_update_ends_at_propose(fact_flow, new):
    hold(fact_flow)
    updating_to(fact_flow, new)
    assert ends_at_propose(fact_flow) is True


@pytest.mark.parametrize(
    "new", ["41.27.54", f"{HELD}-rc.1", "41.28.0"], ids=["later", "a pre-release", "a minor"]
)
def test_rule_36_another_new_version_isn_t_held(fact_flow, new):
    hold(fact_flow)
    updating_to(fact_flow, new)
    assert ends_at_propose(fact_flow) is False


@pytest.mark.parametrize("name", ["dep-zq3", "dep-zq31x", "DEP-ZQ31"])
def test_rule_36_another_dependency_isn_t_held(fact_flow, name):
    hold(fact_flow, dependency=name)
    updating_to(fact_flow, HELD)
    assert ends_at_propose(fact_flow) is False


def test_rule_36_another_member_s_hold_doesn_t_hold_the_update(fact_flow):
    hold(fact_flow, member=ANOTHER_MEMBER_NAME)
    updating_to(fact_flow, HELD)
    assert ends_at_propose(fact_flow) is False


def test_rule_36_a_lifted_hold_ends_nothing(fact_flow):
    hold(fact_flow)
    fact_flow.record.add(lifted(EARLIER))
    updating_to(fact_flow, HELD)
    assert ends_at_propose(fact_flow) is False


@pytest.mark.parametrize("ended", [closed, cancelled], ids=["closed", "cancelled"])
def test_rule_36_a_hold_on_work_closed_or_cancelled_still_ends_it(fact_flow, ended):
    hold(fact_flow)
    fact_flow.record.add(ended(EARLIER))
    updating_to(fact_flow, HELD)
    assert ends_at_propose(fact_flow) is True


def test_rule_36_one_standing_hold_among_lifted_ones_ends_it(fact_flow):
    hold(fact_flow)
    fact_flow.record.add(lifted(EARLIER))
    hold(fact_flow, work="work-00")
    updating_to(fact_flow, HELD)
    assert ends_at_propose(fact_flow) is True
