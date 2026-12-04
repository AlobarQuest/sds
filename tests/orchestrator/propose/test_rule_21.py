"""Rule 21 at Propose: every step of the joined stage can be run again, later, and adds nothing
twice and raises nothing."""

from datetime import timedelta

import pytest

from sds.orchestrator.entries import CaseForTheWarden
from tests.orchestrator.propose.conftest import flag, items, reply

DRAFTS = {
    "drafted": lambda limit: reply(),
    "flagged": lambda limit: flag(CaseForTheWarden.TOO_VAGUE.value),
    "too big": lambda limit: reply(may_touch=items(limit + 1)),
    "refused": lambda limit: "not a draft",
}


@pytest.mark.parametrize("draft", DRAFTS)
def test_rule_21_each_step_run_again_later_adds_nothing(flow, drafting, draft):
    drafting(DRAFTS[draft](flow.size_limit))
    end = flow.run()
    whole = list(flow.record.kept)
    # The request is the first entry, as Intake stores it; every point after it is gone back to.
    for length in range(1, len(whole)):
        flow.record.kept = whole[:length]
        flow.now = flow.start + timedelta(minutes=length + 1)
        assert flow.run() == end
        assert flow.record.kept == whole


@pytest.mark.parametrize("draft", DRAFTS)
def test_rule_21_the_last_step_run_again_adds_nothing_and_asks_no_model(flow, drafting, draft):
    drafting(DRAFTS[draft](flow.size_limit))
    end = flow.run()
    whole = list(flow.record.kept)
    asked = len(flow.model.placed)
    flow.now = flow.start + timedelta(hours=1)
    assert flow.step() == end
    assert flow.record.kept == whole
    assert len(flow.model.placed) == asked
