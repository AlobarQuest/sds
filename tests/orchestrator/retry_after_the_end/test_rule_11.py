"""Rule 11 and D-153: the retry of a stop on ended work names the Warden the login checker names,
and a client's login retries nothing."""

import pytest

from sds.intake.answers import Taken
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken
from tests.orchestrator.retry_after_the_end.conftest import Stopping


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_11_the_retry_names_the_warden_the_login_checker_names(how):
    stopping = Stopping(how)
    stopping.stop()
    stopping.retry()
    [retried] = stopping.retries()
    assert retried.by == WHO_CLOSED


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_11_a_clients_login_retries_nothing(how):
    stopping = Stopping(how)
    stopping.stop()
    answer = stopping.retry(checker=KnowsOneToken(stopping.token, who=stopping.flow.client))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "doesn't accept" in answer.reason
    assert stopping.retries() == []
    assert stopping.place().stopped is not None
