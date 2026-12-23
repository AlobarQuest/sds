"""One member's work rolling back at Watch and report, and other work placed by hand at Release, in
one record, for the wait at Release beside a rollback."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Happened, Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.conftest import Watching

OTHER_WORK = "other-work"
KIND = "a security patch"


class Beside:
    """`watching` is the work whose release fails its health check, and `flow` its flow."""

    def __init__(self):
        self.watching = Watching(deployed=True).fails_and_goes_back()
        self.flow = self.watching.flow

    def other(self, work=OTHER_WORK, kind=KIND, member=None):
        """Other work of the member's, or of `member`'s, which has just reached Release."""
        flow = self.flow
        [first, *_] = flow.record.entries(flow.work)
        module = Actor(ActorKind.MODULE, "module-1")
        flow.record.add(
            Happened(
                work=work,
                stage=Stage.INTAKE,
                round=1,
                by=module,
                at=flow.now,
                client=first.client,
                member=member or first.member,
                fact=f"the fact of {work}",
                kind=kind,
            )
        )
        flow.record.add(
            Moved(work=work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now)
        )
        return work

    def asks(self, work):
        """The other work's ask at Release, with no reply yet."""
        flow = self.flow
        [first, *_] = flow.record.entries(work)
        call = ModuleCall(
            name="an ask of the module", ask="{}", module="module-1", may_act_on=(first.member,)
        )
        flow.record.add(
            Called(
                work=work,
                stage=Stage.RELEASE,
                round=1,
                by=flow.instance,
                at=flow.now,
                call=call,
            )
        )

    def step_of(self, work=OTHER_WORK):
        return self.flow.orchestrator.step(work, self.flow.now)


@pytest.fixture
def beside():
    return Beside()
