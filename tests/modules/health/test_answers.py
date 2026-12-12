"""A health read's answer has three values and can't be read as true or false (build
quality 2)."""

import pytest

from sds.checks.result import Answer
from sds.modules.health.answers import HealthAnswer


@pytest.mark.parametrize(
    "answer",
    [
        HealthAnswer(Answer.PASSED),
        HealthAnswer(Answer.FAILED, reason="a reason"),
        HealthAnswer(Answer.COULDNT_CHECK, reason="a reason"),
    ],
)
def test_an_answer_cant_be_read_as_true_or_false(answer):
    with pytest.raises(TypeError):
        bool(answer)


@pytest.mark.parametrize(
    "given",
    [
        {"answer": Answer.PASSED, "reason": "a reason"},
        {"answer": Answer.FAILED},
        {"answer": Answer.FAILED, "reason": "   "},
        {"answer": Answer.COULDNT_CHECK},
        {"answer": Answer.COULDNT_CHECK, "reason": "   "},
        {"answer": Answer.COULDNT_CHECK, "reason": None},
        {"answer": "passed"},
        {"answer": None},
    ],
)
def test_an_answer_of_the_wrong_shape_is_refused(given):
    with pytest.raises(ValueError):
        HealthAnswer(**given)
