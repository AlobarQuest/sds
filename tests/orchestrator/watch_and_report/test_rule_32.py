"""Rule 32 where the wait meets the time limits: the orchestrator isn't built with a wait that isn't
below Watch and report's time limit, and the refusal names the setting."""

from datetime import timedelta

import pytest

from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import Stage
from sds.watch_and_report.wait import WAIT


def limits(watch_and_report):
    return TimeLimits(
        {
            stage: watch_and_report if stage is Stage.WATCH_AND_REPORT else timedelta(days=2)
            for stage in Stage
        }
    )


@pytest.mark.parametrize("wait", [3600, 3601], ids=["at the limit", "over it"])
def test_rule_32_a_wait_not_below_watch_and_reports_limit_is_refused_by_name(flow, wait):
    flow.limits = limits(timedelta(hours=1))
    flow.wait = wait
    with pytest.raises(ValueError, match=WAIT.name):
        flow.step()


def test_rule_32_a_wait_below_watch_and_reports_limit_builds_it(flow):
    flow.limits = limits(timedelta(hours=1))
    flow.wait = 3599
    assert flow.orchestrator.wait == 3599
