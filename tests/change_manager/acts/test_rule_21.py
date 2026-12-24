"""Rule 21, the pages' part: an act sent twice adds one entry and does no more."""

import pytest

from sds.orchestrator.entries import Cancelled, Retried
from sds.orchestrator.stages import Stage
from tests.change_manager.acts.test_from_the_page_to_the_record import (
    ENTRY,
    failed_drafts,
    held,
    late,
    stuck,
    under_way,
)
from tests.orchestrator.stuck.conftest import add_refusal, stuck_entry


@pytest.mark.parametrize(
    ("act", "make"),
    [
        ("close", lambda: late(Stage.DECIDE)),
        ("close", stuck),
        ("retry", stuck),
        ("retry", failed_drafts),
        ("lift", held),
    ],
    ids=["close before Make", "close", "retry", "retry at Propose", "lift"],
)
def test_rule_21_a_wardens_act_sent_twice_adds_one_entry(act, make, people):
    flow = make()
    _client, warden = people(flow)
    action = warden.forms()[act]["action"]
    assert [warden.post(action).status_code for _ in range(2)] == [303, 409]
    assert len(flow.of(ENTRY[act])) == 1


def test_rule_21_an_old_retry_form_doesnt_act_on_work_stuck_again_in_the_same_round(people):
    flow = stuck()
    _client, warden = people(flow)
    action = warden.forms()["retry"]["action"]
    assert warden.post(action).status_code == 303
    add_refusal(flow, "merge again")
    flow.record.add(stuck_entry(flow, "merge again"))

    assert warden.post(action).status_code == 409
    assert len(flow.of(Retried)) == 1
    assert warden.does("retry").status_code == 303


def test_rule_21_a_cancel_sent_twice_adds_one_entry(people):
    flow = under_way(Stage.MAKE)
    client, _warden = people(flow)
    action = client.forms()["cancel"]["action"]
    assert [client.post(action).status_code for _ in range(2)] == [303, 409]
    assert len(flow.of(Cancelled)) == 1
