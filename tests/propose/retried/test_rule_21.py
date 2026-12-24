"""The Warden's retry of a request at Propose, as SDS reads it (rule 21): a request whose drafts all
failed gets its tries and its time limit again, and its tries' numbers go on rising. Each here is
put in the record by hand; `test_the_act.py` holds the Warden's act that adds one, and the last two
tests here send that act twice."""

from datetime import timedelta

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Replied, Retried, Stopped
from sds.orchestrator.stages import Stage
from sds.propose.draft_tries import MOST_TRIES
from sds.propose.stage import DRAFT_CALL
from tests.orchestrator.close.conftest import Spy
from tests.orchestrator.conftest import START, Flow
from tests.propose.draft.conftest import reply
from tests.propose.retried.conftest import (
    failed_request,
    goes_past_its_limit,
    numbers,
    place_of,
)
from tests.propose.station.conftest import (
    WORDS,
    ScriptedModel,
    asked,
    one_request,
    replied,
    station,
)

LATER = START + timedelta(hours=5)


def retried(work, name, at=LATER, round=1):
    return Retried(
        work=work, stage=Stage.PROPOSE, round=round, by=Flow.warden, at=at, call_name=name
    )


def test_rule_21_a_retry_gives_the_draft_its_tries_again_and_the_numbers_go_on():
    record = one_request()
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES * 3)))
    drafting = station(model, record=record)
    work = asked().work
    for given in (1, 2, 3):
        for _ in range(MOST_TRIES + 2):
            assert drafting.call(asked()) is None
        assert numbers(record, work) == list(range(1, MOST_TRIES * given + 1))
        record.add(retried(work, str(MOST_TRIES * given)))


def test_rule_21_a_retry_of_another_round_gives_no_tries():
    record = one_request()
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES + 1)))
    drafting = station(model, record=record)
    work = asked().work
    for _ in range(MOST_TRIES):
        drafting.call(asked())
    drafting.call(asked(round=2))
    record.add(retried(work, "1", round=2))
    assert drafting.call(asked()) is None
    assert len(model.sent) == MOST_TRIES + 1


def test_rule_21_the_retried_request_has_its_time_limit_again_and_goes_on(record):
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES)), replied(reply()))
    flow = failed_request(record, model)
    flow.now = LATER
    late = flow.limits.past(place_of(flow), flow.now)
    assert late is not None

    record.add(retried(flow.work, str(MOST_TRIES)))

    [kept] = [entry for entry in record.entries(flow.work) if type(entry) is Retried]
    assert (kept.stage, kept.name) == (Stage.PROPOSE, str(MOST_TRIES))
    place = place_of(flow)
    assert (place.stage, place.limit_counts_from) == (Stage.PROPOSE, LATER)
    assert flow.limits.past(place, flow.now) is None

    assert flow.step().kind is StepKind.REPLIED
    assert numbers(record, flow.work) == list(range(1, MOST_TRIES + 2))
    entries = record.entries(flow.work)
    assert [entry.name for entry in entries if type(entry) is Replied] == [DRAFT_CALL]
    for _ in range(10):
        if place_of(flow).stage is not Stage.PROPOSE:
            break
        flow.step()
    entries = record.entries(flow.work)
    assert not [entry for entry in entries if type(entry) is Stopped]
    assert [entry.stage for entry in entries if type(entry) is Moved][-1] is Stage.DECIDE


def test_rule_21_a_retry_sent_twice_adds_one_entry(record, retry):
    flow = failed_request(record, ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES))))
    goes_past_its_limit(flow)
    assert retry(flow) == STORED
    again = retry(flow)
    assert (again.taken, again.refusal) == (Taken.REFUSED, Refusal.CANT_RETRY)
    assert len([entry for entry in record.entries(flow.work) if type(entry) is Retried]) == 1


def test_rule_21_two_retries_at_once_add_one_entry_and_both_are_stored(record, retry):
    flow = failed_request(record, ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES))))
    goes_past_its_limit(flow)
    racing = Spy(record, before_add=lambda: retry(flow))
    assert retry(flow, record=racing) == STORED
    assert len([entry for entry in record.entries(flow.work) if type(entry) is Retried]) == 1
