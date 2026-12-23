"""Rule 30: Healthchecks' reply is checked. Only its own `OK` says the heartbeat was taken: it can
answer 200 to an address it doesn't know."""

import pytest

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import Reply
from tests.landlord.conftest import log_lines


@pytest.mark.parametrize(
    ("reply", "taken"),
    [
        (Reply(200, b"OK"), True),
        (Reply(200, b"OK (not found)"), False),
        (Reply(200, b"<html>sign in</html>"), False),
        (Reply(404, b"not found"), False),
        (Reply(429, b"OK"), False),
    ],
)
def test_rule_30_only_healthchecks_own_ok_says_it_was_taken(heartbeat, capfd, reply, taken):
    beating, _ = heartbeat(reply)
    beating.beat(Result("made up", Answer.PASSED))
    said = [(line["event"], line["status"]) for line in log_lines(capfd.readouterr())]
    assert said == ([] if taken else [("the heartbeat wasn't taken", reply.status)])
