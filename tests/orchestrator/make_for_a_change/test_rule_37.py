"""Rule 37, Make for a change's part: a model's work has a budget. Make for a change asks a model
for the change, and the model never finishes it: every reply costs 1 and changes nothing. Each ask
is told the cost left after the replies before it, Make asks exactly the budget's attempts, and
then the work stops, with no further ask on a later step.

Make for a change isn't built (B1), so this fails until it is: `recorded_failures.toml` lists it.
"""

from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import StepKind

ATTEMPTS = 2
COST = 100


def test_rule_37_make_for_a_changes_model_calls_are_held_to_the_budget(making_a_change):
    making_a_change.flow.budget = Budget(attempts=ATTEMPTS, cost=COST)

    flow = making_a_change.run_at_make()

    assert [asked.cost_limit for asked in flow.model.placed] == [COST, COST - 1]
    assert flow.step().kind is StepKind.STOPPED
    assert len(flow.model.placed) == ATTEMPTS
