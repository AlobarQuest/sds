"""Propose's draft station: it sends the draft call to the model through the model station's
adapter, and replies with a draft the reader doesn't refuse."""

import pytest

from sds.modules.model_station.contract import Speaker
from sds.orchestrator.calls import Reply
from sds.orchestrator.stages import Stage
from sds.propose.draft import DRAFT_PARTS
from sds.propose.draft_station import SYSTEM, DraftStation
from sds.propose.stage import OtherWorkNotSettledError
from tests.propose.draft.conftest import LIMIT, flag, items, reply
from tests.propose.station.conftest import (
    MODEL,
    Others,
    ScriptedModel,
    asked,
    replied,
    station,
)


def test_a_good_draft_is_the_reply_as_the_model_with_its_cost():
    model = ScriptedModel(replied(reply(), cost=5))
    assert station(model).call(asked()) == Reply(by=MODEL, data=reply(), cost=5)


def test_the_model_is_sent_the_fixed_words_and_the_ask_alone():
    model = ScriptedModel(replied(reply()))
    station(model).call(asked())
    [conversation] = model.sent
    assert conversation.system == SYSTEM
    [turn] = conversation.turns
    assert (turn.speaker, turn.text) == (Speaker.SDS, asked().call.ask)


@pytest.mark.parametrize(
    "text", [flag("too vague"), reply(may_touch=items(LIMIT + 1))], ids=["flagged", "too big"]
)
def test_a_draft_that_comes_to_the_warden_is_replied_for_the_conveyor_to_read(text):
    model = ScriptedModel(replied(text))
    answer = station(model).call(asked())
    assert answer is not None
    assert answer.data == text


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY])
def test_a_call_at_another_stage_goes_to_the_other_station_and_sends_nothing(stage):
    model, others = ScriptedModel(), Others()
    answer = station(model, others).call(asked(stage=stage))
    assert answer == Reply(by=MODEL, data="from the other station")
    assert [each.stage for each in others.asked] == [stage]
    assert model.sent == []


def test_another_call_at_propose_is_refused_as_the_callers_mistake():
    with pytest.raises(ValueError, match="the draft call"):
        station(ScriptedModel()).call(asked(name="another call"))


def test_the_fixed_words_name_each_part_of_a_draft():
    for part in DRAFT_PARTS:
        assert f'"{part}"' in SYSTEM


def test_work_with_no_request_raises_before_anything_is_sent():
    class NoEntries:
        def entries(self, work):
            return ()

    model = ScriptedModel(replied(reply()))
    drafting = DraftStation(MODEL, model, NoEntries(), size_limit=LIMIT, others=Others())
    with pytest.raises(OtherWorkNotSettledError):
        drafting.call(asked())
    assert model.sent == []
