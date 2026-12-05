"""Rule 11, the Warden's path's part: the close names the Warden the login checker names for the
token. Change Manager's credential only opens the path, and is never who acted."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Closed
from tests.orchestrator.close.conftest import KnowsOneToken

ANOTHER_WARDEN = Actor(ActorKind.WARDEN, "made-up-another-warden")


@pytest.fixture
def wardens_checker(token):
    return KnowsOneToken(token, who=ANOTHER_WARDEN)


def test_rule_11_the_close_names_the_warden_the_token_names(close, came, record):
    assert close().json() == {"taken": "stored"}
    [entry] = [entry for entry in record.entries(came.work) if type(entry) is Closed]
    assert entry.by == ANOTHER_WARDEN
