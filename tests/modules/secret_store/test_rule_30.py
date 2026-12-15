"""Rule 30, the secret store station's part: an ask is read strictly, by the shape of its call. An
ask of no call's shape, or one its call's reader refuses, is refused before anything is sent, in
words that don't repeat it, and is never replied to."""

import pytest

from tests.identity_and_secrets.landlord.conftest import MERGED, RESOURCE_NAME
from tests.modules.secret_store.conftest import secret_store_call

MARKER = "zz-secret-store-marker-r30"

ASKS = {
    "not JSON": f"not json {MARKER}",
    "empty": "",
    "keys no call has": f'{{"{MARKER}": 1}}',
    "a key added to a deploy's": (
        f'{{"resource": "{RESOURCE_NAME}", "commit": "{MERGED}", "{MARKER}": 1}}'
    ),
    "a commit that isn't one": f'{{"resource": "{RESOURCE_NAME}", "commit": "{MARKER}"}}',
    "a launch that isn't a name": f'{{"launch": "{MARKER} X"}}',
    "a step that isn't a number": (
        f'{{"launch": "launch-1", "step": "{MARKER}", "command": ["npm"], "time_limit_s": 5}}'
    ),
}


@pytest.mark.parametrize("ask", ASKS.values(), ids=ASKS.keys())
def test_rule_30_an_ask_of_no_calls_shape_is_refused_sending_nothing(station, landlord, ask):
    with pytest.raises(ValueError) as refused:
        station.call(secret_store_call(ask))
    assert MARKER not in str(refused.value)
    assert landlord.sent == []
