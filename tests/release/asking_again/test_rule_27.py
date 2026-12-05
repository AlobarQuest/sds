"""Rule 27 for the write's tries: an earlier round's tries never count in this round, which asks
for its own candidate from its first try."""

from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS, AtRelease, put_reply


def test_rule_27_an_earlier_rounds_tries_never_count():
    at = AtRelease(round=2)
    for number in range(1, TRIES + 1):
        at.reply(put_reply(ANSWERS["couldn't check"]), round=1, name=try_name(PUT, number))
    returned = at.run()
    assert returned.call is not None
    assert returned.call.name == PUT
