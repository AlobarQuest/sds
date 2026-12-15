"""Rule 25, the toolchain station's part: its read deletes nothing, so a call that names something
to delete is refused before a token is asked for or anything is sent."""

import pytest

from sds.modules.toolchain.spec_form_call import MODULE
from sds.modules.toolchain.spec_form_call import ask as spec_form_ask
from sds.orchestrator.calls import ModuleCall
from tests.modules.toolchain.station.conftest import COMMIT, asking


def test_rule_25_a_call_that_names_something_to_delete_is_refused_sending_nothing(
    station, github, tokens
):
    asked = asking(
        ModuleCall(
            name="spec-form",
            ask=spec_form_ask("left-pad", COMMIT),
            module=MODULE,
            may_act_on=("x",),
            may_delete=("x",),
        )
    )
    with pytest.raises(ValueError):
        station.call(asked)
    assert (github.sent, tokens.asked) == ([], [])
