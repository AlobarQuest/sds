"""Work held at Watch and report with nothing rolled back, on the conveyor (D-154 addition 3, D-156
change 4): deployed work whose candidate holds a statement that names a setting, and whose health
read after the release failed, when the app wasn't failing before the merge, or SDS can't say.

`held_as_is(before)` builds it: the scripted Release asks the health read before the merge,
answered `before`, then the write and its running-commit read; Watch and report's read confirms the
merged commit, and its health read fails. Decide's line names `approval` as what approved the work,
when it's given. The Warden's close and retry are `tests/orchestrator/watch_and_report/stuck/
conftest.py`'s; `lift` and `cancel` send the Warden's lift and the client's cancel through their
paths, at the flow's time.
"""

import secrets

from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.close.conftest import KnowsOneToken as WardensChecker
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED

# Distinctive, so a test can show no text names it.
SETTING = "PAGE_SIZE_ZQ81"
A_STATEMENT = ((ItemKind.SETTING, SETTING),)


def held_as_is(before=PASSED, approval=None):
    """Deployed work with a statement, whose health read before the merge answers `before`, passed
    by default, and whose health read after the release fails, stepped until it's held."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    if approval is not None:
        watching.flow.stages[Stage.DECIDE].script = lambda given: Returned(
            Outcome.DONE, "approved", facts=(APPROVED_BY.said(approval),)
        )
    watching.statement = A_STATEMENT
    watching.reads = [COMMIT]
    watching.healths = [before, FAILED]
    watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


def made_up_token():
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


def lift(watching, round=1):
    """The Warden's lift of the hold in `round`, through its path."""
    flow = watching.flow
    token = made_up_token()
    arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=round)
    return lift_the_hold(flow.record, WardensChecker(token), arrived)


def cancel(watching):
    """The client's cancel, through its path."""
    flow = watching.flow
    token = made_up_token()
    arrived = CancelArrival(work=flow.work, token=token, at=flow.now)
    return cancel_my_work(flow.record, ClientsChecker(token), arrived)


def place_of(watching) -> Place:
    flow = watching.flow
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place
