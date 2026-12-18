"""Rule 21 at Propose's draft station: asking again does no harm, and work never waits silently.

The same call again gives the same reply and sends nothing. A bad reply is asked again up to
`MOST_TRIES` sends; after the last, the station sends no more and gives no reply, so the work waits
at Propose and the stage's time limit raises it as an alert.
"""

from sds.propose.draft_station import MOST_TRIES
from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import WORDS, ScriptedModel, asked, replied, station


def test_rule_21_the_same_call_again_gives_the_same_reply_and_sends_nothing():
    model = ScriptedModel(replied(reply()))
    drafting = station(model)
    first = drafting.call(asked())
    assert drafting.call(asked()) == first
    assert len(model.sent) == 1


def test_rule_21_after_its_tries_the_station_waits_and_sends_no_more():
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES)), replied(reply()))
    drafting = station(model)
    assert [drafting.call(asked()) for _ in range(MOST_TRIES + 2)] == [None] * (MOST_TRIES + 2)
    assert len(model.sent) == MOST_TRIES


def test_rule_21_each_round_has_its_own_tries():
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES)), replied(reply()))
    drafting = station(model)
    for _ in range(MOST_TRIES):
        drafting.call(asked(round=1))
    assert drafting.call(asked(round=2)) is not None


def test_rule_21_tries_is_a_small_whole_number():
    assert type(MOST_TRIES) is int and 1 < MOST_TRIES <= 5
