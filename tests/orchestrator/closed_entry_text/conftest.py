"""Work closed or cancelled through the act itself, at each stage from Make on, for the tests of
what its `Closed` or `Cancelled` entry says was done there (HQ decision D-151).

Each work is `Watching`'s, with Watch and report's own stage joined. `cancel` and `close` send the
act at the flow's time with a token their checker names the client or the Warden for. The texts are
written out here, so a test doesn't read them from the code it checks.
"""

from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import KnowsOneToken as KnowsTheClient
from tests.orchestrator.close.conftest import KnowsOneToken as KnowsTheWarden
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import BASE

TOKEN = SecretValue("made-up-token-the-area-makes-up")

MADE = f"Make had made the candidate {COMMIT}, on the base {BASE}"
NOTHING_MADE = "Make had made nothing yet"
VERIFY_HAD = f"Verify had the candidate {COMMIT}, on the base {BASE}"
NO_LINE = "Verify's check hadn't given its line"


def given_its_line(outcome):
    return f"Verify's check had given its line: {outcome.value}"


def cancel(flow, record=None):
    arrived = CancelArrival(work=flow.work, token=TOKEN, at=flow.now)
    return cancel_my_work(record or flow.record, KnowsTheClient(TOKEN), arrived)


def close(flow, record=None):
    arrived = CloseArrival(work=flow.work, token=TOKEN, at=flow.now)
    return close_the_work(record or flow.record, KnowsTheWarden(TOKEN), arrived, limits=flow.limits)


def ended(flow):
    """The one cancel or close the record holds."""
    [entry] = flow.of(Cancelled) + flow.of(Closed)
    return entry


def at_verify_with_its_line():
    """Work whose Verify gave its done line, waiting for the client's acceptance."""
    watching = Watching()
    flow = watching.run_to(Stage.VERIFY)
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING
    return watching
