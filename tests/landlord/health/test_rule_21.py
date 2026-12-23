"""Rule 21: a heartbeat that isn't sent is logged, and the next beat sends it again."""

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import ATTEMPTS
from tests.landlord.conftest import log_lines
from tests.landlord.health.conftest import TAKEN


def test_rule_21_a_send_that_fails_is_logged_and_the_next_beat_sends_again(
    heartbeat, address, capfd
):
    beating, sender = heartbeat(*[OSError("no route")] * ATTEMPTS, TAKEN)
    passed = Result("made up", Answer.PASSED)
    beating.beat(passed)
    [line] = log_lines(capfd.readouterr())
    assert line["event"] == "the heartbeat wasn't sent"
    beating.beat(passed)
    assert [each.url for each in sender.sent] == [address] * (ATTEMPTS + 1)
    assert log_lines(capfd.readouterr()) == []
