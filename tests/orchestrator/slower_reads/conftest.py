"""Deployed work at Watch and report whose app reports another commit than the one released, stepped
as the runner steps it: a pass every `PASS` seconds, each until the work waits. The running-commit
station has its pause and, past the time limit, its slower reads, as the wiring joins them. The app
reports `reports` at every read, None for one that couldn't check."""

from datetime import timedelta

from sds.modules.running_commit import call as running_commit
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.paused_reads import PausedReads
from sds.orchestrator.stages import Stage
from sds.watch_and_report.slower_reads import SlowerReads
from tests.orchestrator.conftest import GOING_ON
from tests.orchestrator.watch_and_report.conftest import COMMIT, OTHER, Watching
from tests.watch_and_report.conftest import read_reply

PASS = 30
EVERY = timedelta(minutes=15)
LIMIT = timedelta(minutes=10)


class Waiting(Watching):
    """With `rolls_back`, the app fails its health check once it reports the merged commit, and the
    rollback's deploy never takes: the app goes on reporting the merged commit."""

    def __init__(self, rolls_back=False):
        super().__init__(deployed=True)
        self.flow.limits = TimeLimits(dict.fromkeys(Stage, LIMIT))
        self.reports: str | None = OTHER
        self.read_at = []
        if rolls_back:
            self.fails_and_goes_back()
            self.reports = COMMIT
        self.run_to_watch_and_report()
        self.restart()

    def restart(self):
        """The instance's memory is lost, and its record isn't."""
        flow = self.flow
        flow.modules[running_commit.MODULE] = SlowerReads(
            self.running,
            PausedReads(self.running, pause=PASS, clock=lambda: flow.now),
            every=EVERY,
            limits=flow.limits,
            record=flow.record,
            clock=lambda: flow.now,
        )

    def _read(self, placed):
        if placed.stage is not Stage.WATCH_AND_REPORT:
            return super()._read(placed)
        self.read_at.append(self.flow.now)
        return read_reply(self.reports)

    def one_pass(self):
        """The pass's last step."""
        self.flow.now += timedelta(seconds=PASS)
        while True:
            step = self.flow.step()
            if step.kind not in GOING_ON:
                return step

    def passes(self, time):
        """A pass every `PASS` seconds for `time`. Gives back each one's last step."""
        return [self.one_pass() for _ in range(time // timedelta(seconds=PASS))]

    def past_its_limit(self):
        """Step until the first read past the time limit was recorded or is out."""
        self.passes(LIMIT + timedelta(minutes=2))
        assert self.flow.orchestrator.past_limit(self.flow.work, self.flow.now) is not None
        self.read_at.clear()
        return self
