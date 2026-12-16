"""Rule 37, Make for a change's part: a model's work has a budget. Make for a change asks a model
for the change, each ask is told the cost left after the replies before it, each of which cost 1,
and its asks stop at the budget's attempts.

Make for a change isn't built (B1), so this fails until it is: `recorded_failures.toml` lists it.
"""

from sds.orchestrator.budget import Budget

ATTEMPTS = 2
COST = 100


def test_rule_37_make_for_a_changes_model_calls_are_held_to_the_budget(making_a_change):
    making_a_change.flow.budget = Budget(attempts=ATTEMPTS, cost=COST)

    flow = making_a_change.run_at_make()

    limits = [asked.cost_limit for asked in flow.model.placed]
    assert 0 < len(limits) <= ATTEMPTS
    assert limits == [COST - spent for spent in range(len(limits))]
