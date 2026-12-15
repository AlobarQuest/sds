"""Rule 30, the GitHub station's part: an ask is read strictly, by the shape of its call. An ask of
no call's shape, or one its call's reader refuses, is refused before a token is asked for or
anything is sent, in words that don't repeat it. It's never replied to, so never read as passed."""

import pytest

from sds.modules.github import put_call
from sds.modules.github.answers import CouldntCheck
from tests.modules.github.station.conftest import MEMBER, github_call

MARKER = "zz-station-marker-r30"
COMMIT = "a" * 40

ASKS = {
    "not JSON": f"not json {MARKER}",
    "empty": "",
    "a list": f'["{MARKER}"]',
    "keys no call has": f'{{"{MARKER}": 1}}',
    "a key added to a call's": f'{{"commit": "{COMMIT}", "{MARKER}": 1}}',
    "a commit that isn't one": f'{{"commit": "{MARKER}"}}',
    "a key given twice": f'{{"commit": "{COMMIT}", "commit": "{COMMIT}"}}',
    "a round that isn't a number": (
        f'{{"work": "w", "round": "{MARKER}", "launch": "l", "base": "{COMMIT}", "message": "m"}}'
    ),
}


@pytest.mark.parametrize("ask", ASKS.values(), ids=ASKS.keys())
def test_rule_30_an_ask_of_no_calls_shape_is_refused_sending_nothing(station, github, tokens, ask):
    with pytest.raises(ValueError) as refused:
        station.call(github_call(ask, may_act_on=(MEMBER,)))
    assert MARKER not in str(refused.value)
    assert (github.sent, tokens.asked) == ([], [])


def test_rule_30_a_reply_is_read_back_strictly_by_its_calls_reader(station, github, tokens):
    station_reply = station.call(github_call(put_call.ask(COMMIT, "b" * 40), may_act_on=(MEMBER,)))
    with pytest.raises(CouldntCheck):
        put_call.read_reply(station_reply.data, "c" * 40, "b" * 40)
