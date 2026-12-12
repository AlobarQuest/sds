"""Rule 11, the Warden's path's part: the close and the lift name the Warden the login checker
names for the token. Change Manager's credential only opens the path, and is never who acted. A
login that names the client lifts nothing."""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Closed, Lifted
from tests.instance.web.wardens_paths.conftest import LIFTS
from tests.orchestrator.close.conftest import KnowsOneToken, Says

ANOTHER_WARDEN = Actor(ActorKind.WARDEN, "made-up-another-warden")


@pytest.fixture
def wardens_checker(token):
    return KnowsOneToken(token, who=ANOTHER_WARDEN)


def test_rule_11_the_close_names_the_warden_the_token_names(close, came, record):
    assert close().json() == {"taken": "stored"}
    [entry] = [entry for entry in record.entries(came.work) if type(entry) is Closed]
    assert entry.by == ANOTHER_WARDEN


def test_rule_11_the_lift_names_the_warden_the_token_names(lift, flow, held_work, record):
    assert lift().json() == {"taken": "stored"}
    [entry] = [entry for entry in record.entries(flow.work) if type(entry) is Lifted]
    assert entry.by == ANOTHER_WARDEN


def test_rule_11_the_lift_route_takes_no_login_that_names_the_client(
    application_with, headers, flow, held_work, record
):
    the_client = Actor(ActorKind.PERSON_AT_THE_CLIENT, "made-up-client")
    names_the_client = Says(TokenAnswer(Checked.WHO_IT_IS, actor=the_client))
    response = application_with(wardens_checker=names_the_client).post(
        LIFTS, json={"work": flow.work, "round": 1}, headers=headers()
    )
    assert response.status_code == 503
    assert [entry for entry in record.entries(flow.work) if type(entry) is Lifted] == []
