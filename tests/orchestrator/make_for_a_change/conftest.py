"""Work someone asked for, on the conveyor with Make's own stage joined, whose approved version
names no dependency, so it's Make for a change. The landlord and the GitHub module are
`tests.make.change`'s fakes; the model station is scripted, and replies to each call with "a
reply", which is no attempt's end, at a cost of 1.
"""

import pytest

from sds.orchestrator.calls import Reply
from tests.make.change.conftest import ChangeFlow


class MakingAChange:
    def __init__(self, flow):
        self.flow = flow
        self.flow.model.script = lambda placed: Reply(self.flow.model_actor, "a reply", cost=1)

    def run_at_make(self, steps=40):
        """Step until the work leaves Make, or for `steps` steps. Gives back the flow."""
        return self.flow.run_at_make(steps)


@pytest.fixture
def making_a_change():
    return MakingAChange(ChangeFlow())
