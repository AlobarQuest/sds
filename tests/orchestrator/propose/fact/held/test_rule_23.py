"""Rule 23 for the hold check at Propose: a reader that raises with a secret's shape in its message
is refused, and the reason names only the error's type."""

from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.propose.fact.conftest import secret_shaped
from tests.orchestrator.propose.fact.held.conftest import HELD, RaisingHolds, updating_to


def test_rule_23_a_hold_read_that_raises_a_secret_s_shape_names_only_the_type(fact_flow):
    updating_to(fact_flow, HELD)
    held = secret_shaped()
    fact_flow.held_updates = RaisingHolds(ConnectionError(f"the store said {held}"))
    step = fact_flow.step()
    assert (step.kind, step.reason) == (
        StepKind.REFUSED,
        "the held updates couldn't be read: ConnectionError",
    )
    assert held not in step.reason
