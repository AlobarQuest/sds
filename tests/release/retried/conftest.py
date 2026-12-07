"""Work that Release gave out as stuck, and that the Warden retried, on the conveyor.

The station answers each call to the write by its name: `answers` holds the answer for a call name,
and any other name gets GitHub's own refusal. The Warden's retry is added to the record by hand
here; `test_the_retry_act.py` makes it through `sds.orchestrator.retry_the_work`.
"""

import pytest

from sds.modules.github import put_call
from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.release.stage import PUT
from tests.orchestrator.conftest import Flow
from tests.release.conftest import ANSWERS, Releasing, put_reply

REFUSED = ANSWERS[f"refused: {Why.GITHUB.name}"]


def after_retry(number):
    """The name of Release's call after the Warden's retry `number`, written out here so a test
    doesn't read it from the code it checks."""
    return f"{PUT}, after the Warden's retry {number}"


class Retrying(Releasing):
    def __init__(self, flow):
        super().__init__(flow)
        self.answers = {}
        flow.module.script = self.by_name

    def by_name(self, placed):
        answer = self.answers.get(placed.call.name, REFUSED)
        made, verified = put_call.asked(placed.call.ask)
        return put_reply(answer, made, verified)

    def stuck(self):
        """Step until Release gives the work out as stuck on its first call."""
        flow = self.to_the_reply()
        assert flow.step().kind is StepKind.STUCK
        return flow

    def retry(self):
        """The Warden's retry of the last stuck entry."""
        flow = self.flow
        last = flow.of(Stuck)[-1]
        flow.record.add(
            Retried(
                work=flow.work,
                stage=Stage.RELEASE,
                round=last.round,
                by=flow.warden,
                at=flow.now,
                call_name=last.call_name,
            )
        )
        return flow

    def place(self):
        place = where_it_stands(self.flow.work, self.flow.record.entries(self.flow.work))
        assert place is not None
        return place


@pytest.fixture
def retrying():
    """Work someone asked for, stuck at Release in round 1, before the Warden's retry."""
    retrying = Retrying(Flow())
    retrying.stuck()
    return retrying
