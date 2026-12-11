"""Rule 11 and D-153: the second close names the Warden the login checker names, and a client's
login closes nothing."""

import pytest

from sds.intake.answers import Taken
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken
from tests.orchestrator.second_close.conftest import ENDINGS, Ending


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_11_the_second_close_names_the_warden_the_login_checker_names(how):
    ending = Ending(how)
    ending.stop()
    ending.close()
    assert ending.second().by == WHO_CLOSED


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_11_a_clients_login_closes_nothing(how):
    ending = Ending(how)
    ending.stop()
    kept = list(ending.flow.record.kept)
    answer = ending.close(checker=KnowsOneToken(ending.token, who=ending.flow.client))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "doesn't accept" in answer.reason
    assert ending.flow.record.kept == kept
    assert ending.place().stopped is not None
