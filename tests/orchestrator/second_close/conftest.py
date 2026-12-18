"""Work the Warden closed, or the client cancelled, at Make or later, that SDS stopped at Watch and
report, and the Warden's second close of it (D-153).

`Ending` wraps `retry_after_the_end`'s `Stopping`, and sends the Warden's close with the token its
checker accepts, at the flow's time unless it's given one. The account texts are written out here,
so a test doesn't read them from the code it checks.
"""

from datetime import timedelta

from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Closed, Outcome, Stopped
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import close_at
from tests.orchestrator.retry_after_the_end.conftest import Stopping
from tests.orchestrator.watch_and_report.conftest import COMMIT, EARLIER_COMMIT, Watching

ENDINGS = ["closed", "cancelled"]
NONE_LEFT = "Watch and report left no round branch"


def left(flow, *rounds):
    """The account that names the round branch of each of `rounds` as left."""
    return "; ".join(
        f"Watch and report left the round branch {round_branch(flow.work_name(), round)}"
        for round in rounds
    )


class Ending(Stopping):
    def close(self, at=None, checker=None, record=None):
        arrived = CloseArrival(work=self.flow.work, token=self.token, at=at or self.flow.now)
        return close_the_work(
            record or self.flow.record,
            checker or self.checker,
            arrived,
            limits=self.flow.limits,
        )

    def closes(self):
        return self.flow.of(Closed)

    def second(self):
        """The latest second close the record keeps."""
        return [entry for entry in self.closes() if entry.second][-1]

    def stop_by_hand(self):
        """A stop at Watch and report where the work stands, as the conveyor adds one."""
        place = self.place()
        assert place.stage is Stage.WATCH_AND_REPORT
        self.flow.record.add(
            Stopped(
                work=self.flow.work,
                stage=place.stage,
                round=place.round,
                by=self.flow.instance,
                at=self.flow.now,
                reason="a stop the test adds",
            )
        )


def closed_at_watch_and_report():
    """Work closed at Watch and report, before its stage ran, then stopped there: its second close
    is at the place of its first."""
    watching = Watching()
    watching.run_to(Stage.WATCH_AND_REPORT)
    close_at(watching.flow, Stage.WATCH_AND_REPORT)
    return Ending(watching=watching)


def far_past_the_limit(ending):
    return ending.watching.arrival() + ending.flow.limits.of(Stage.WATCH_AND_REPORT) * 10


SECOND = timedelta(seconds=1)


def ended_on_round_2():
    """Work whose first round failed at Verify, closed at Release in its second round, so Watch and
    report deletes two round branches. The second's delete is refused once, which stops it."""
    watching = Watching(commits={1: EARLIER_COMMIT, 2: COMMIT})
    flow = watching.flow
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.FAILED if given.round == 1 else Outcome.DONE, "checked"
    )
    watching.run_to(Stage.RELEASE)
    close_at(flow, Stage.RELEASE)
    return Ending(watching=watching, refused_round=2)
