"""Rule 36: a rolled-back change is held, and only then. Work stuck before the app is back gives out
no hold. A refused deploy says plainly that the app is still running the failed release (D-162),
and every way the default branch doesn't follow says the app runs the commit before the merge."""

import pytest

from sds.watch_and_report.revert import APP_IS_BACK
from tests.watch_and_report.stuck.conftest import AFTER_THE_HOLD, BEFORE_THE_HOLD, refused_deploy


@pytest.mark.parametrize("way", BEFORE_THE_HOLD)
def test_rule_36_work_stuck_before_the_app_is_back_was_never_held(way):
    due, _, _ = BEFORE_THE_HOLD[way]
    at = due()

    assert (at.hold, at.run().held) == (None, None)


def test_rule_36_a_refused_deploy_says_the_app_still_runs_the_failed_release():
    assert "the app is still running the failed release" in refused_deploy().run().line


@pytest.mark.parametrize("way", AFTER_THE_HOLD)
def test_rule_36_work_stuck_once_held_says_the_app_runs_the_commit_before_the_merge(way):
    due, _, _ = AFTER_THE_HOLD[way]

    assert "the app runs the commit before the merge" in due().run().line
    assert "the app runs the commit before the merge" in APP_IS_BACK
