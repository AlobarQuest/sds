"""Rule 7, the Warden's page's part: only the client approves. The page has no form that answers,
approves, accepts, or sets a directive, and each act on it adds its own entry and nothing else."""

import pytest

from sds.orchestrator.entries import Accepted, Answered
from sds.orchestrator.stages import Stage
from tests.change_manager.acts.test_from_the_page_to_the_record import ENTRY, WORKS, late


@pytest.mark.parametrize("name", WORKS)
def test_rule_7_the_wardens_page_offers_only_the_wardens_acts(name, people):
    _client, warden = people(WORKS[name][0]())
    assert set(warden.acts()) <= ENTRY.keys()
    for form in warden.forms().values():
        assert [box["name"] for box in form["inputs"]] == ["confirm"]


@pytest.mark.parametrize("path", ["versions/1/answer", "rounds/1/acceptance", "cancel"])
def test_rule_7_the_wardens_view_takes_no_answer_acceptance_or_cancel(path, people):
    flow = late(Stage.VERIFY)
    before = list(flow.record.kept)
    _client, warden = people(flow)
    assert warden.post(f"{warden.path}/{path}").status_code in {404, 405}
    assert flow.record.kept == before
    assert flow.of(Answered) == [] and flow.of(Accepted) == []
