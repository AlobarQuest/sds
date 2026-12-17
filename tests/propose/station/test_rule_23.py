"""Rule 23 at Propose's draft station: what it logs of a try names the work, the round, the try, its
cost, and a reason in fixed words, never the model's reply."""

import pytest
from structlog.testing import capture_logs

from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import (
    WORDS,
    WORK,
    ScriptedModel,
    asked,
    couldnt_check,
    replied,
    station,
)


@pytest.mark.parametrize(
    "bad", [replied(WORDS), replied(reply(restatement=[WORDS])), couldnt_check()]
)
def test_rule_23_a_refused_try_is_logged_without_the_reply(bad):
    with capture_logs() as logs:
        station(ScriptedModel(bad)).call(asked())
    [logged] = logs
    assert (logged["work"], logged["round"], logged["try_number"]) == (WORK, 1, 1)
    assert WORDS not in repr(logs)
