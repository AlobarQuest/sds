"""Rule 21 at Propose's draft station: asking again does no harm, and work never waits silently.

A bad reply is asked again up to the draft's tries; after the last, the station sends no more and
gives no reply, so the work waits at Propose and the stage's time limit raises it as an alert. The
tries are counted from the record, so a restart gives none again.
"""

from sds.orchestrator.entries import DraftTried
from sds.propose.draft_tries import MOST_TRIES
from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import (
    WORDS,
    ScriptedModel,
    asked,
    one_request,
    replied,
    station,
)


def test_rule_21_after_its_tries_the_station_waits_and_sends_no_more():
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES)), replied(reply()))
    drafting = station(model)
    assert [drafting.call(asked()) for _ in range(MOST_TRIES + 2)] == [None] * (MOST_TRIES + 2)
    assert len(model.sent) == MOST_TRIES


def test_rule_21_after_a_restart_the_tries_the_record_holds_are_not_given_again():
    record = one_request()
    first = ScriptedModel(replied(WORDS), replied(WORDS))
    for _ in range(2):
        station(first, record=record, tries=3).call(asked())
    restarted = ScriptedModel(replied(WORDS), replied(reply()))
    drafting = station(restarted, record=record, tries=3)
    assert [drafting.call(asked()) for _ in range(2)] == [None, None]
    assert len(restarted.sent) == 1
    tries = [entry.number for entry in record.entries(asked().work) if type(entry) is DraftTried]
    assert tries == [1, 2, 3]


def test_rule_21_each_round_has_its_own_tries():
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES)), replied(reply()))
    drafting = station(model)
    for _ in range(MOST_TRIES):
        drafting.call(asked(round=1))
    assert drafting.call(asked(round=2)) is not None


def test_rule_21_the_station_keeps_nothing_that_grows():
    drafting = station(ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES))))
    for _ in range(MOST_TRIES):
        drafting.call(asked())
    assert not [value for value in vars(drafting).values() if isinstance(value, dict | list | set)]


def test_rule_21_a_reply_the_conveyor_didnt_keep_is_a_try_under_the_same_count():
    record = one_request()
    model = ScriptedModel(replied(reply(), cost=2), replied(reply(), cost=3))
    drafting = station(model, record=record, tries=2)
    assert drafting.call(asked()) is not None
    # The conveyor didn't keep that reply, so it asks again: a second try, which costs both sends.
    again = drafting.call(asked())
    assert again is not None and again.cost == 5
    assert drafting.call(asked()) is None
    assert len(model.sent) == 2
    tries = [entry for entry in record.entries(asked().work) if type(entry) is DraftTried]
    assert [(entry.number, entry.reason) for entry in tries] == [(1, None), (2, None)]
