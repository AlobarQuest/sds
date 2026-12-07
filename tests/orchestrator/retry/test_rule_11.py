"""Rule 11, the Warden's retry: a retry names the Warden the login token checker names, and no one
else's login retries."""

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.intake.answers import Refusal, Taken
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken, Says
from tests.orchestrator.retry.conftest import retries_of


def test_rule_11_the_retry_names_the_warden_the_login_checker_names(flow, stuck, retry):
    stuck()
    retry()
    [entry] = retries_of(flow)
    assert entry.by == WHO_CLOSED


def test_rule_11_a_token_the_checker_refuses_retries_nothing(flow, stuck, retry):
    stuck()
    refusal = LoginRefusal.NOT_SIGNED_BY_THE_SERVICE
    answer = retry(by=Says(TokenAnswer(Checked.REFUSED, refusal=refusal)))
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert retries_of(flow) == []


def test_rule_11_a_login_that_names_the_client_retries_nothing(flow, stuck, retry, token):
    """The path can't tell whether the client's login was meant for it (D-128)."""
    stuck()
    answer = retry(by=KnowsOneToken(token, who=flow.client))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "doesn't accept" in answer.reason
    assert retries_of(flow) == []
