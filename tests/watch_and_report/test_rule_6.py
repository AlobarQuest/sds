"""Rule 6: every stage is accounted for. Work that names no round branch and has no read gets
Watch and report's "nothing was needed" line, with its reason."""

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.entries import Outcome
from sds.propose.what_it_may_touch import ItemKind
from tests.watch_and_report.conftest import DOESNT_DEPLOY, AtWatch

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
