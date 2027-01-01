"""Rule 13, Propose's draft station: a model never holds a secret. The credential the model
station's adapter holds never reaches the conversation the model is sent, on a first try or after
a refused one: the model is told its instructions, the ask, and the refusal's fixed words alone."""

from sds.checks.secret_shapes import kinds_in
from sds.propose.draft_station import AGAIN, SYSTEM
from sds.propose.refusals import Refusal
from tests.modules.model_station.conftest import key
from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import WORDS, ScriptedModel, asked, replied, station


class HoldsAKey(ScriptedModel):
    """A model whose adapter holds its credential, as the real ones do."""

    def __init__(self, *answers):
        super().__init__(*answers)
        self.key = key()


def test_rule_13_the_draft_station_tells_the_model_its_instructions_and_the_ask_alone():
    model = HoldsAKey(replied(WORDS), replied(reply()))
    drafting, asking = station(model), asked()
    assert drafting.call(asking) is None
    assert drafting.call(asking) is not None

    told = [(each.system, *(turn.text for turn in each.turns)) for each in model.sent]
    ask = asking.call.ask
    again = AGAIN.format(reason=Refusal.NOT_A_DRAFT.value)
    assert told == [(SYSTEM, ask), (SYSTEM, f"{ask}\n\n{again}")]
    assert [kind for texts in told for text in texts for kind in kinds_in(text)] == []
