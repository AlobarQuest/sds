"""Rule 34, Make for a change's model loop: the model runs only the commands the member's footprint
picks. Any other command it asks for never reaches the launch, and the model is told so."""

import json

import pytest

from sds.make.model_loop import NOT_ALLOWED
from sds.modules.toolchain.npm_commands import DECLARED
from tests.make.change.conftest import DONE, PART, TEST, ChangeFlow, Model

UNPICKED = next(each.lead for name, each in DECLARED.items() if name not in PART.commands)


@pytest.mark.parametrize(
    "command", [("sh", "-c", "true"), UNPICKED], ids=["undeclared", "declared, not picked"]
)
def test_rule_34_a_command_the_member_didnt_pick_never_reaches_the_launch(command):
    model = Model(json.dumps({"action": "run", "command": command}), TEST, DONE)
    flow = ChangeFlow(model)
    flow.run_at_make()

    assert [ran for _, _, ran in flow.landlord.runs] == [("npm", "test")]
    assert NOT_ALLOWED in model.sent[1].turns[-1].text
    assert " ".join(UNPICKED) not in model.sent[0].turns[0].text
