"""Rule 36: a rolled-back change is held, and only then. Work stuck after the failed health check
gives out no hold: nothing was rolled back. A refused deploy of the revert says plainly that the
app is still running the failed release (D-162)."""

import pytest

from tests.watch_and_report.stuck.conftest import STUCK, refused_deploy


@pytest.mark.parametrize(("due", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_36_stuck_work_gives_out_no_hold(due, name):
    assert due().run().held is None


def test_rule_36_a_refused_deploy_of_the_revert_says_the_app_still_runs_the_failed_release():
    returned = refused_deploy().run()

    assert "the app is still running the failed release" in returned.line
