"""Who may retry and close work stuck or waiting at Make (D-165, D-145 as D-165 applies it), and the
refusals' words, which name Make."""

from datetime import timedelta

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator import waiting as waits
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.closing import CantClose
from sds.orchestrator.entries import Called, Closed, Retried
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from sds.record.retried_check import NAMES_NOTHING_TO_RETRY
from tests.orchestrator.stuck_at_make.conftest import INSTALL, at_make, place_of


def cant(answer, refusal, why):
    assert answer.taken is Taken.REFUSED
    assert answer.reason == f"{refusal.value}: {why.value}"


def test_stuck_work_at_make_is_retried_naming_the_stuck_entry(flow, stuck, retry):
    stuck()
    assert retry() == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.call_name) == (Stage.MAKE, INSTALL)
    assert place_of(flow).stuck is None


def test_stuck_work_at_make_is_closed_at_make(flow, stuck, close):
    stuck()
    assert close() == STORED
    [entry] = flow.of(Closed)
    assert entry.stage is Stage.MAKE


def test_waiting_work_at_make_is_waiting_there_and_not_at_release(flow, waiting):
    waiting()
    place = place_of(flow)
    past = flow.orchestrator.past_limit(flow.work, flow.now)
    assert waits.is_waiting(place, past)
    assert not waits.is_waiting_at_release(place, past)
    assert waits.is_waiting_at_make(place, past)


def test_waiting_work_at_make_is_retried_naming_the_latest_reply(flow, waiting, retry):
    waiting()
    assert retry() == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.call_name) == (Stage.MAKE, INSTALL)


def test_waiting_work_at_make_is_closed(flow, waiting, close):
    waiting()
    assert close() == STORED
    assert [entry.stage for entry in flow.of(Closed)] == [Stage.MAKE]


def test_a_retry_of_waiting_work_sent_again_within_the_restarted_limit_is_refused(
    flow, waiting, retry
):
    waiting()
    assert retry() == STORED
    kept = list(flow.record.kept)
    cant(retry(flow.now + timedelta(minutes=1)), Refusal.CANT_RETRY, CantRetry.NOT_STUCK_OR_WAITING)
    assert flow.record.kept == kept


def test_work_at_make_within_its_limit_is_refused_both_acts(flow, retry, close):
    flow.run_to(Stage.MAKE)
    cant(retry(), Refusal.CANT_RETRY, CantRetry.NOT_STUCK_OR_WAITING)
    cant(close(), Refusal.CANT_CLOSE, CantClose.DIDNT_COME_TO_THE_WARDEN)


def test_a_call_out_at_make_refuses_the_retry_of_waiting_work(flow, waiting, retry):
    waiting()
    call = ModuleCall(name="launch", ask="made-up", module="module-1")
    flow.record.add(Called(**at_make(flow), by=flow.instance, call=call))
    cant(retry(), Refusal.CANT_RETRY, CantRetry.A_CALL_IS_OUT)
    assert flow.of(Retried) == []


def test_nothing_replied_at_make_refuses_the_retry_of_waiting_work(flow, retry):
    flow.run_to(Stage.MAKE)
    flow.now += flow.limits.of(Stage.MAKE) + timedelta(seconds=1)
    cant(retry(), Refusal.CANT_RETRY, CantRetry.NOTHING_REPLIED)
    assert flow.of(Retried) == []


def test_the_refusals_name_make():
    assert CantRetry.NOT_STUCK_OR_WAITING.value.startswith(
        "the work isn't stuck at Make, Release, or Watch and report, or waiting at Make, "
        "Verify, or Release past its time limit, "
    )
    assert CantRetry.NOTHING_REPLIED.value == "nothing has replied in this round where it waits"
    assert "Make" in NAMES_NOTHING_TO_RETRY
