"""Work that came to the Warden at Propose: a request a model or a module called too big, too
vague, or not offered (HQ decision D-101)."""

import pytest

from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden
from sds.orchestrator.stages import Stage


@pytest.fixture
def came(flow):
    """Take the flow's work to Propose, and add the entry there: too vague, called by a model,
    unless the test says otherwise."""

    def add(case=CaseForTheWarden.TOO_VAGUE, by=None):
        flow.run_to(Stage.PROPOSE)
        entry = came_to_the_warden(flow, case, by or flow.model_actor)
        flow.record.add(entry)
        return entry

    return add


def came_to_the_warden(flow, case=CaseForTheWarden.TOO_VAGUE, by=None, **changes):
    values = {"work": flow.work, "stage": Stage.PROPOSE, "round": 1, "at": flow.now}
    return CameToTheWarden(**(values | changes), by=by or flow.model_actor, case=case)
