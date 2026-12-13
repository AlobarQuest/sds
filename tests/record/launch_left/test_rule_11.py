"""Rule 11: a launch left at Make is the instance's entry, as a stage's own line is. No other kind
of actor writes one."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import LaunchLeft, WhyLeft
from sds.orchestrator.stages import Stage
from sds.record.samples import WEST


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_rule_11_only_the_instance_writes_a_launch_left(work, kind):
    with pytest.raises(ValueError, match="can't be by"):
        LaunchLeft(
            work=work,
            stage=Stage.MAKE,
            round=1,
            by=Actor(kind, "someone"),
            at=WEST,
            why=WhyLeft.REFUSED,
        )
