"""One member's work rolling back at Watch and report, and other work placed by hand at Release, in
one record, for the wait at Release beside a rollback."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Happened, Moved, Stopped
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.close.conftest import KnowsOneToken as WardensChecker
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import CHECKS_FAILED

OTHER_WORK = "other-work"
KIND = "a security patch"


class Beside:
    """`watching` is the work whose release fails its health check, and `flow` its flow."""

    def __init__(self):
        self.watching = Watching(deployed=True).fails_and_goes_back()
        self.flow = self.watching.flow
        self.token = SecretValue(f"made-up-{secrets.token_hex(16)}")

    def held(self):
        """The app is back and the work held, and the default branch still holds the merge."""
        assert self.watching.run().kind is StepKind.CHANGE_HELD
        return self

    def stuck(self):
        """Held, and then stuck on the revert's failed check, with the branch still behind."""
        self.watching.checks = [CHECKS_FAILED]
        assert self.watching.rolls_back().kind is StepKind.STUCK
        return self

    def stopped(self):
        """A stop at Watch and report where the work stands, as the conveyor adds one."""
        flow = self.flow
        flow.record.add(
            Stopped(
                work=flow.work,
                stage=Stage.WATCH_AND_REPORT,
                round=1,
                by=flow.instance,
                at=flow.now,
                reason="a stop the test adds",
            )
        )
        return self

    def close(self):
        """The answer to the Warden's close of the rolled-back work."""
        flow = self.flow
        arrived = CloseArrival(flow.work, self.token, flow.now)
        checker = WardensChecker(self.token)
        return close_the_work(flow.record, checker, arrived, limits=flow.limits)

    def cancel(self):
        """The answer to the client's cancel of the rolled-back work."""
        flow = self.flow
        arrived = CancelArrival(flow.work, self.token, flow.now)
        return cancel_my_work(flow.record, ClientsChecker(self.token), arrived)

    def lift(self):
        """The answer to the Warden's lift of the rolled-back work's hold."""
        flow = self.flow
        arrived = LiftArrival(work=flow.work, token=self.token, at=flow.now, round=1)
        return lift_the_hold(flow.record, WardensChecker(self.token), arrived)

    def waits(self, work=OTHER_WORK):
        """Whether the other work's step waits for the rollback, naming the work rolled back."""
        kept = len(self.flow.record.kept)
        step = self.step_of(work)
        if step.kind is not StepKind.WAITING:
            return False
        assert "is rolled back" in step.reason
        assert self.flow.work in step.reason
        assert step.alert is False
        assert len(self.flow.record.kept) == kept
        return True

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
