"""A send's answer has three values and can't be read as true or false (build quality 2)."""

import pytest

from sds.modules.alert_hub.answers import Send, SendAnswer


@pytest.mark.parametrize("answer", list(Send))
def test_a_send_cant_be_read_as_true_or_false(answer):
    with pytest.raises(TypeError):
        bool(answer)


def test_an_answer_cant_be_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(SendAnswer(Send.SENT, outcome="created"))


@pytest.mark.parametrize(
    "given",
    [
        {"answer": Send.SENT},
        {"answer": Send.SENT, "outcome": "created", "reason": "a reason"},
        {"answer": Send.REFUSED},
        {"answer": Send.REFUSED, "outcome": "created", "reason": "a reason"},
        {"answer": Send.COULDNT_SEND, "alert_id": "an id", "reason": "a reason"},
        {"answer": "sent", "outcome": "created"},
    ],
)
def test_an_answer_of_the_wrong_shape_is_refused(given):
    with pytest.raises(ValueError):
        SendAnswer(**given)
