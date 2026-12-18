"""The model station's contract: a cost that wasn't read is couldn't check, at a cost of 0."""

import pytest

from sds.modules.model_station.contract import ModelAnswer, Said, cost_unread


def test_a_cost_that_was_not_read_is_couldnt_check_at_a_cost_of_0():
    answer = cost_unread("no usage")
    assert (answer.answer, answer.cost, answer.cost_unread) == (Said.COULDNT_CHECK, 0, True)


@pytest.mark.parametrize(
    ("said", "cost"), [(Said.REPLIED, 0), (Said.COULDNT_CHECK, 5)], ids=["replied", "a cost"]
)
def test_a_cost_that_was_not_read_is_refused_with_a_reply_or_a_cost(said, cost):
    reason = "" if said is Said.REPLIED else "no usage"
    with pytest.raises(ValueError, match="wasn't read"):
        ModelAnswer(said, cost, reason=reason, cost_unread=True)
