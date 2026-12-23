"""Rule 4: a restart enters at Intake like any work. An app that's down and isn't restarted starts
no work anywhere: its report goes to the Warden alone."""

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Happened
from sds.orchestrator.stages import Stage
from sds.record.member_entries import Reported
from tests.members_and_directives.restart.conftest import NAME


def test_rule_4_a_restart_enters_at_intake_as_a_fact_and_a_report_alone_enters_nowhere(flow):
    flow.stands(flow.asks())
    before = list(flow.record.kept)

    flow.report()

    assert len(flow.downs) == 1
    assert (flow.record.kept, flow.member_record.entries(NAME)) == (before, ())

    flow.later(hours=1, minutes=5)
    flow.report()

    [opened] = flow.record.kept[len(before) :]
    assert (type(opened), opened.stage, opened.by.kind) == (
        Happened,
        Stage.INTAKE,
        ActorKind.MODULE,
    )
    [fact] = flow.member_record.entries(NAME)
    assert (type(fact), fact.name) == (Reported, opened.fact)
