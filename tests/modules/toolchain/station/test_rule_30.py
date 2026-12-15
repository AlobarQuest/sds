"""Rule 30, the toolchain station's part: an ask that isn't the spec form read's shape is refused
before a token is asked for or anything is sent, in words that don't repeat it."""

import pytest

from sds.modules.toolchain.spec_form_call import MODULE
from sds.orchestrator.calls import ModuleCall
from tests.modules.toolchain.station.conftest import COMMIT, asking

MARKER = "zz-toolchain-marker-r30"

ASKS = {
    "not JSON": f"not json {MARKER}",
    "empty": "",
    "another key": f'{{"name": "left-pad", "commit": "{COMMIT}", "{MARKER}": 1}}',
    "a name that isn't npm's": f'{{"name": "{MARKER} /x", "commit": "{COMMIT}"}}',
    "a commit that isn't one": f'{{"name": "left-pad", "commit": "{MARKER}"}}',
}


@pytest.mark.parametrize("ask", ASKS.values(), ids=ASKS.keys())
def test_rule_30_an_ask_of_another_shape_is_refused_sending_nothing(station, github, tokens, ask):
    with pytest.raises(ValueError) as refused:
        station.call(asking(ModuleCall(name="spec-form", ask=ask, module=MODULE)))
    assert MARKER not in str(refused.value)
    assert (github.sent, tokens.asked) == ([], [])
