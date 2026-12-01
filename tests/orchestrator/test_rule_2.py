"""Rule 2, the orchestrator's part: work that nothing covers waits, and the wait is an alert.

Decide asks what covers the act. When nothing does, it asks the client, as rule 1 needs, and the
client hasn't answered yet.
"""

from sds.members_and_directives.coverage import Coverage, Known, what_covers
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

MEMBER = Member("app-a", Client("Client A", "a login at the client's identity provider"))
KIND = KindOfChange("test routine update")
NOTHING_COVERS = Known(
    directives=(),
    house_rule_kinds={rule.number: frozenset() for rule in HOUSE_RULES},
    turned_off=(),
)


def decide(given):
    covers = what_covers(MEMBER, KIND, NOTHING_COVERS)
    if covers.answer is Coverage.COVERED:
        return Returned(Outcome.DONE, "a directive or a house rule covers it")
    ask = PersonCall(name="approval", ask=covers.reason, of=ActorKind.PERSON_AT_THE_CLIENT)
    return Returned(Outcome.CALL, "nothing covers it, so the client is asked", call=ask)


def test_rule_2_work_nothing_covers_waits_and_raises_an_alert(flow):
    covers = what_covers(MEMBER, KIND, NOTHING_COVERS)
    assert covers.answer is Coverage.NOT_COVERED
    flow.stages[Stage.DECIDE].script = decide
    flow.person.script = lambda placed: None

    step = flow.run()

    assert step.kind is StepKind.WAITING
    assert flow.visits()[-1][0] is Stage.DECIDE
    assert flow.stages[Stage.MAKE].given == []
    assert step.alert is True
    assert covers.reason in step.reason
