"""Work the Warden closed, or the client cancelled, at Make or later, that SDS stopped at Watch and
report, and the Warden's retry of it (D-153).

`Stopping` wraps `Watching`'s work, ended by default at Verify, and has the GitHub module give a
reply that deletes a branch its call doesn't name, the first `refusals` times it's asked to delete
the branch of `refused_round`: the conveyor refuses that reply and stops the work at Watch and
report. `retry` sends the Warden's retry with a token the checker accepts, at the flow's time unless
it's given one.
"""

import secrets
from dataclasses import replace

from sds.identity_and_secrets.values import SecretValue
from sds.modules.github import branch_delete_call
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.ended_after_make.conftest import close_at, ended_at
from tests.orchestrator.watch_and_report.conftest import COMMIT, EARLIER_COMMIT, Watching

NOT_ITS_BRANCH = "a-branch-the-call-doesnt-name"
REFUSED_REPLY = "is refused: it deleted something the call doesn't name"


class Stopping:
    def __init__(self, how="closed", refusals=1, watching=None, refused_round=1):
        self.watching = ended_at(Stage.VERIFY, how) if watching is None else watching
        self.flow = self.watching.flow
        self.token = SecretValue(f"made-up-{secrets.token_hex(16)}")
        self.checker = KnowsOneToken(self.token)
        self.refusals = refusals
        self.refused = round_branch(self.flow.work_name(), refused_round)
        self.asked: list[str] = []
        deletes = self.watching.github.script

        def script(placed):
            branch, _ = branch_delete_call.asked(placed.call.ask)
            self.asked.append(branch)
            reply = deletes(placed)
            assert reply is not None
            if branch == self.refused and self.refusals > 0:
                self.refusals -= 1
                return replace(reply, deleted=(NOT_ITS_BRANCH,))
            return reply

        self.watching.github.script = script

    def stop(self):
        """Run the work until the conveyor stops it at Watch and report."""
        step = self.watching.run()
        assert step.kind is StepKind.STOPPED, step
        assert REFUSED_REPLY in step.reason
        assert self.place().stage is Stage.WATCH_AND_REPORT
        return step

    def retry(self, at=None, checker=None, record=None, round=1):
        arrived = RetryArrival(
            work=self.flow.work, token=self.token, at=at or self.flow.now, round=round
        )
        return retry_the_work(
            record or self.flow.record,
            checker or self.checker,
            arrived,
            limits=self.flow.limits,
            draft_tries=self.flow.draft_tries,
        )

    def place(self):
        place = where_it_stands(self.flow.work, self.flow.record.entries(self.flow.work))
        assert place is not None
        return place

    def stops(self):
        return self.flow.of(Stopped)

    def retries(self):
        return self.flow.of(Retried)


def closed_on_round_2():
    """Work whose first round failed at Verify, closed at Release in its second round, so Watch and
    report deletes two round branches. The second's delete is refused once."""
    watching = Watching(commits={1: EARLIER_COMMIT, 2: COMMIT})
    flow = watching.flow
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.FAILED if given.round == 1 else Outcome.DONE, "checked"
    )
    watching.run_to(Stage.RELEASE)
    assert flow.visits()[-1] == (Stage.RELEASE, 2)
    close_at(flow, Stage.RELEASE)
    return Stopping(watching=watching, refused_round=2)
