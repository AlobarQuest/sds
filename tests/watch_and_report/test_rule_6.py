"""Rule 6: every stage is accounted for. Work that names no round branch and has no read gets
Watch and report's "nothing was needed" line, with its reason. Ended work has no read, and its line
never says Release deployed no app (D-152)."""

import pytest

from sds.make.candidate import Candidate
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.entries import Outcome
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.stage import ENDED_LINE, NOTHING_LINE
from tests.watch_and_report.conftest import COMMIT, DOESNT_DEPLOY, AtWatch, branch, station

NO_COMMIT = Candidate(statement=((ItemKind.SETTING, "PAGE_SIZE"),))


@pytest.mark.parametrize(
    "at",
    [
        AtWatch(made=[None], released=None),
        AtWatch(made=[NO_COMMIT], part=DOESNT_DEPLOY),
    ],
    ids=["Make made nothing", "a candidate with no commit"],
)
def test_rule_6_no_round_branch_and_no_read_gives_nothing_was_needed_with_its_reason(at):
    returned = at.run()

    assert returned.outcome is Outcome.NOTHING_NEEDED
    assert returned.call is None
    assert returned.line.strip()


def test_rule_6_ended_work_release_deployed_gets_a_line_naming_its_branch_and_no_read():
    """D-152: the close is the stage's account, so the line names each branch and reads nothing."""
    calls, returned = AtWatch(deployed=True, ended=True).answer(station(reads=[COMMIT]))

    assert [call.module for call in calls] == [GITHUB]
    assert (returned.outcome, returned.line) == (
        Outcome.DONE,
        f"the round branch {branch(1)} was deleted",
    )


def test_rule_6_ended_work_release_deployed_with_no_branch_doesnt_say_no_app_was_deployed():
    returned = AtWatch(made=[NO_COMMIT], deployed=True, ended=True).run()

    assert returned.outcome is Outcome.NOTHING_NEEDED
    assert returned.line == ENDED_LINE
    assert returned.line != NOTHING_LINE


def test_rule_6_ended_work_release_didnt_deploy_with_no_branch_says_no_app_was_deployed():
    returned = AtWatch(made=[NO_COMMIT], ended=True).run()

    assert (returned.outcome, returned.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
