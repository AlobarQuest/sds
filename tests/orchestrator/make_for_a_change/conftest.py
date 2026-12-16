"""Work someone asked for, on the conveyor with Make's own stage joined, whose approved version
names no dependency, so it's Make for a change, which isn't built (B1). The model station replies
to each call with a cost of 1.
"""

import pytest

from sds.make.stage import MakeStage
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Proposed
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.orchestrator.make_part.conftest import (
    THE_CLIENT,
    THE_MEMBER,
    THE_PART,
    MakingFlow,
    Reader,
    gives,
)

A_CHANGE = ProposalVersion(
    restatement="Show prices on the menu.",
    what_would_change="The menu page.",
    may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "app/menu.py"),)),
    client=THE_CLIENT.name,
    member=THE_MEMBER.name,
    what_the_client_sees="Prices on the menu.",
)


class MakingAChange:
    def __init__(self, flow):
        self.flow = flow
        self.flow.stages[Stage.MAKE] = MakeStage(
            image="registry.example/sds/launch@sha256:" + "0" * 64,
            cpu_millicores=1_000,
            memory_mib=2_048,
            launch_time_limit_s=1_800,
            install_time_limit_s=600,
        )
        self.flow.model.script = lambda placed: Reply(self.flow.model_actor, "a reply", cost=1)

    def run_at_make(self, steps=40):
        """Step until the work leaves Make, or for `steps` steps. Gives back the flow."""
        flow = self.flow
        flow.run_to(Stage.MAKE)
        flow.record.add(
            Proposed(
                work=flow.work,
                stage=Stage.PROPOSE,
                round=1,
                by=flow.model_actor,
                at=flow.now,
                number=1,
                version=A_CHANGE,
            )
        )
        for _ in range(steps):
            flow.step()
            if flow.visits()[-1][0] is not Stage.MAKE:
                break
        return flow


@pytest.fixture
def making_a_change():
    return MakingAChange(MakingFlow(Reader(gives(THE_MEMBER, THE_PART))))
