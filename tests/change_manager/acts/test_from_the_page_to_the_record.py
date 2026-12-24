"""Each act on a work, from the form on its page to the entry in the instance's record: the form is
there only where the act has an effect, and the entry names who acted, at the stage and round where
the work stood."""

from datetime import timedelta

import pytest

from sds.change_manager.page_text import WAITS_FOR_THE_WARDEN
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, DraftTried, Lifted, Retried, Stopped
from sds.orchestrator.stages import Stage
from tests.change_manager.test_pages import Page
from tests.decide.conftest import WHO_ANSWERED
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.lift.conftest import held_work
from tests.orchestrator.stuck.conftest import add_refusal, stuck_entry
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.propose.station.conftest import MODEL

PAST = timedelta(hours=1, seconds=1)
ENTRY = {"close": Closed, "retry": Retried, "lift": Lifted}


def under_way(stage):
    return Watching().run_to(stage)


def late(stage):
    flow = under_way(stage)
    flow.now += PAST
    return flow


def stopped(stage):
    flow = under_way(stage)
    place = {"work": flow.work, "stage": stage, "round": 1, "at": flow.now}
    flow.record.add(Stopped(**place, by=flow.instance, reason="made up"))
    return flow


def stuck():
    flow = under_way(Stage.RELEASE)
    add_refusal(flow)
    flow.record.add(stuck_entry(flow))
    return flow


def held():
    return held_work().flow


# Each work with the acts its page has for the Warden.
WORKS = {
    **{f"under way at {stage.value}": (lambda at=stage: under_way(at), []) for stage in Stage},
    **{f"late at {stage.value}": (lambda at=stage: late(at), ["close"]) for stage in Stage},
    **{f"stopped at {stage.value}": (lambda at=stage: stopped(at), ["close"]) for stage in Stage},
    "stuck": (stuck, ["close", "retry"]),
    "held": (held, ["close", "lift"]),
}


@pytest.mark.parametrize("name", WORKS)
def test_the_wardens_page_has_each_act_that_has_an_effect_and_each_reaches_the_record(name, people):
    make, acts = WORKS[name]
    _client, warden = people(make())
    assert warden.acts() == acts
    for act in acts:
        flow = make()
        _client, warden = people(flow)
        before = list(flow.record.kept)
        answered = warden.does(act)
        assert (answered.status_code, answered.headers["location"]) == (303, warden.path)
        assert flow.record.kept[:-1] == before
        entry = flow.record.kept[-1]
        assert type(entry) is ENTRY[act]
        assert (entry.by, entry.stage) == (WHO_CLOSED, before[-1].stage)
        # The act has had its effect, so its form is gone.
        assert act not in warden.acts()


def test_a_request_past_its_limit_at_propose_has_a_close_and_no_retry(people):
    flow = under_way(Stage.PROPOSE)
    place = {"work": flow.work, "stage": Stage.PROPOSE, "round": 1, "at": flow.now}
    flow.record.add(DraftTried(**place, by=MODEL, number=1, cost=0, reason=None))
    flow.now += PAST
    _client, warden = people(flow)
    assert warden.acts() == ["close"]
    refused = warden.post(f"{warden.path}/seen/{len(flow.record.kept)}/retry")
    assert refused.status_code == 409
    assert flow.of(Retried) == []


def test_late_work_is_listed_as_waiting_for_the_warden(people):
    _client, warden = people(late(Stage.MAKE))
    warden.path = "/warden"
    assert WAITS_FOR_THE_WARDEN in warden.page().text
    _client, warden = people(under_way(Stage.MAKE))
    warden.path = "/warden"
    assert WAITS_FOR_THE_WARDEN not in warden.page().text


@pytest.mark.parametrize("stage", [Stage.PROPOSE, Stage.DECIDE, Stage.MAKE, Stage.VERIFY])
def test_the_client_cancels_from_the_works_page_until_release_starts(stage, people):
    flow = under_way(stage)
    client, _warden = people(flow)
    assert client.acts() == ["cancel"]
    answered = client.does("cancel")
    assert (answered.status_code, answered.headers["location"]) == (303, client.path)
    [entry] = flow.of(Cancelled)
    assert (entry.by, entry.stage, entry.round) == (WHO_ANSWERED, stage, 1)
    assert client.acts() == []


@pytest.mark.parametrize("stage", [Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_once_release_starts_the_page_has_no_cancel_and_one_sent_is_refused(stage, people):
    flow = under_way(stage)
    client, _warden = people(flow)
    assert client.acts() == []
    refused = client.post(f"{client.path}/cancel")
    assert refused.status_code == 409
    assert "can't be cancelled now" in Page(refused.text).text
    assert flow.of(Cancelled) == []


def test_work_closed_from_the_page_ends(people):
    watching = Watching()
    flow = watching.run_to(Stage.VERIFY)
    flow.now += PAST
    _client, warden = people(flow)
    warden.does("close")
    assert watching.run().kind is StepKind.FINISHED
