"""Rule 25, the Warden's lift of held work: the round branch is named
before its delete, as for other closed work at Watch and report, and the ended run after the lift
asks the GitHub module nothing more."""

from sds.intake.answers import STORED
from sds.orchestrator.calls import ModuleCall
from tests.orchestrator.lift_ended.conftest import branch_of


def test_rule_25_the_branch_is_named_before_its_delete_and_not_asked_again(closed_held, flow, lift):
    branch = branch_of(flow)
    [named] = [
        entry
        for entry in closed_held.calls()
        if isinstance(entry.call, ModuleCall) and branch in entry.call.may_delete
    ]
    assert named.call.may_act_on == (branch,)
    asked = list(closed_held.github.placed)
    assert [placed.call for placed in asked if placed.call == named.call] == [named.call]
    assert lift() == STORED
    closed_held.run()
    assert closed_held.github.placed == asked
