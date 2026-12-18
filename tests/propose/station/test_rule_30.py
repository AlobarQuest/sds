"""Rule 30 at Propose's draft station: a model's reply is checked before it's used. A reply the
draft reader refuses, or the model station's couldn't check, is couldn't check: no reply yet, and
the next ask sends again, under rule 21's tries, telling the model why in fixed words alone."""

import pytest

from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import DraftTried
from sds.propose.draft_station import AGAIN
from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import (
    MODEL,
    WORDS,
    WORK,
    ScriptedModel,
    asked,
    couldnt_check,
    one_request,
    replied,
    station,
)

BAD = {
    "not a draft": replied(WORDS, cost=3),
    "a refused part": replied(reply(restatement=[WORDS]), cost=3),
    "a kind only a module writes": replied(
        reply(may_touch=[["a secret SDS makes for itself", WORDS]]), cost=3
    ),
    "the model station couldn't check": couldnt_check(cost=3),
}


@pytest.mark.parametrize("bad", BAD)
def test_rule_30_a_bad_reply_is_no_reply_yet_and_the_next_ask_sends_again(bad):
    model = ScriptedModel(BAD[bad], replied(reply(), cost=2))
    drafting = station(model)
    assert drafting.call(asked()) is None
    assert drafting.call(asked()) == Reply(by=MODEL, data=reply(), cost=5)
    assert len(model.sent) == 2


@pytest.mark.parametrize("bad", BAD)
def test_rule_30_a_bad_reply_is_never_given_to_the_conveyor(bad):
    model = ScriptedModel(BAD[bad], BAD[bad], BAD[bad])
    drafting = station(model)
    assert [drafting.call(asked()) for _ in range(3)] == [None, None, None]


@pytest.mark.parametrize("bad", BAD)
def test_rule_30_a_retry_tells_the_model_why_in_fixed_words_and_never_its_reply(bad):
    record = one_request()
    model = ScriptedModel(BAD[bad], replied(reply()))
    drafting = station(model, record=record)
    drafting.call(asked())
    drafting.call(asked())
    tried, used = [entry for entry in record.entries(WORK) if type(entry) is DraftTried]
    assert tried.reason is not None and used.reason is None
    [turn] = model.sent[1].turns
    assert turn.text == f"{asked().call.ask}\n\n{AGAIN.format(reason=tried.reason.value)}"
    assert WORDS not in turn.text
