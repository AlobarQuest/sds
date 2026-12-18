"""Rule 13, Make for a change's model loop: a model never holds a secret. The credential the model
station's adapter holds never reaches the conversation the model is sent, nor anything else it's
told, even when the launch's output is all it's told."""

from sds.checks.secret_shapes import kinds_in
from sds.make.model_loop import MOST_OUTPUT_TO_THE_MODEL, SECRET_IN_OUTPUT
from sds.modules.model_station.contract import ModelAnswer, Said
from sds.record.secret_samples import SECRET_SAMPLES
from tests.make.change.conftest import DONE, TEST, WRITE, ChangeFlow, Model
from tests.modules.model_station.conftest import key


class HoldsAKey:
    """An adapter that holds its credential, as the real ones do, and keeps what it's sent."""

    def __init__(self, *texts):
        self.key = key()
        self.texts = list(texts)
        self.sent = []

    def send(self, conversation, /, *, most_cost=None):
        self.sent.append(conversation)
        return ModelAnswer(Said.REPLIED, 1, text=self.texts.pop(0))


def test_rule_13_the_model_is_never_sent_its_stations_credential_or_any_secret():
    model = HoldsAKey(WRITE, TEST, DONE)
    ChangeFlow(model).run_at_make()

    said = [
        text
        for conversation in model.sent
        for text in (conversation.system, *(turn.text for turn in conversation.turns))
    ]
    assert len(model.sent) == 3
    assert all(model.key.reveal() not in text for text in said)
    assert [kind for text in said for kind in kinds_in(text)] == []


def test_rule_13_a_commands_output_that_holds_a_secrets_shape_is_never_told_to_the_model():
    model = Model(TEST, DONE)
    flow = ChangeFlow(model)
    flow.landlord.output = "\n".join(sample for _, sample in SECRET_SAMPLES)
    flow.run_at_make()

    told = model.sent[1].turns[-1].text
    assert SECRET_IN_OUTPUT in told
    assert kinds_in(told) == []


def test_rule_13_a_secret_the_cut_to_the_outputs_end_would_split_is_never_told_to_the_model():
    model = Model(TEST, DONE)
    flow = ChangeFlow(model)
    token = SECRET_SAMPLES[2][1]
    flow.landlord.output = token + "y" * (MOST_OUTPUT_TO_THE_MODEL - len(token) // 2)
    flow.run_at_make()

    assert SECRET_IN_OUTPUT in model.sent[1].turns[-1].text
