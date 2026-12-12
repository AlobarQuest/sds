"""Work whose health read after the release failed at Watch and report, on the conveyor, when SDS
can't say whether the app was already failing before the merge, and the Warden's retry and close of
it (D-157 A).

`failing(before)` builds deployed work whose scripted Release asks the health read before the merge,
answered `before`, then the write and its running-commit read; Watch and report's health read after
the release fails. Couldn't check before is the unknown case. `to_the_failed_read` steps the work
until the stage raises on the failed read, and `past` is the first time past Watch and report's
limit. The Warden's acts are `tests/orchestrator/watch_and_report/stuck/conftest.py`'s.
"""

from datetime import timedelta

from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import COULDNT, FAILED, REVERT_COMMIT

SECOND = timedelta(seconds=1)
A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)


def failing(before=COULDNT, statement=()):
    """Deployed work whose health read before the merge answers `before`, couldn't check by
    default, and whose health read after the release fails, taken until the stage raises on it."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.statement = statement
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [before, FAILED]
    to_the_failed_read(watching)
    return watching


def to_the_failed_read(watching):
    """Step until the stage raises on the failed health read. Gives back what it raised."""
    flow = watching.run_to_watch_and_report()
    for _ in range(40):
        try:
            step = flow.step()
        except StageRaisedError as raised:
            return raised.__cause__
        assert step.kind in (StepKind.RAN, StepKind.REPLIED)
    raise AssertionError("the stage never raised on the failed health read")


def past(watching, after=SECOND):
    """`after` past Watch and report's limit, counted from the work's arrival there."""
    return watching.arrival() + watching.flow.limits.of(Stage.WATCH_AND_REPORT) + after


def place_of(watching) -> Place:
    flow = watching.flow
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place
