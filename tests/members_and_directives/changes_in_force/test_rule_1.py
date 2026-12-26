"""Rules 1 and 7 at Decide, over the member's record: a directive approves only while the client
has it on. Off, Decide asks the client. Turning it off undoes no approval already in the record."""

import pytest

from sds.decide.stage import CouldntCheckError
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.kinds_of_change import (
    KINDS_OF_CHANGE,
    RESTART,
    SECURITY_PATCH,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.member_parts import DirectiveSet
from sds.record.samples import CLIENT, NOON
from tests.members_and_directives.changes_in_force.conftest import THE_NAME, directive, switch
from tests.orchestrator.conftest import Flow
from tests.orchestrator.decide.conftest import Happening

THE_CLIENT_IS_ASKED = "the client is asked"


def at_decide(reads, kind):
    """New work a fact started, whose version is of `kind`, with Decide's stage not yet run."""
    flow = Flow()
    flow.person.script = lambda placed: None
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "it came in", facts=(DOOR.said(Door.SOMETHING_HAPPENED),)
    )
    happening = Happening(flow)
    happening.to_decide(
        reads, frozenset(KINDS_OF_CHANGE), proposed=happening.version(kind=kind.name)
    )
    return happening


def decided(reads, kind=WITHIN_ITS_MAJOR_VERSION):
    """What approves new work of `kind`, that nothing was needed, or that the client is asked."""
    flow = at_decide(reads, kind).flow
    flow.step()
    if any(entry.stage is Stage.DECIDE for entry in flow.of(Called)):
        return THE_CLIENT_IS_ASKED
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    if line.outcome is Outcome.NOTHING_NEEDED:
        return line.outcome
    return APPROVED_BY.read(line.facts)


def test_rule_1_a_directive_approves_only_while_it_is_on(record, reads):
    assert decided(reads) == THE_CLIENT_IS_ASKED
    for change, answer in (
        (directive(1, on=True), Approval.A_DIRECTIVE),
        (directive(2, on=False), THE_CLIENT_IS_ASKED),
        (directive(3, on=True), Approval.A_DIRECTIVE),
    ):
        record.add(change)
        assert decided(reads) == answer


def test_rule_1_a_directive_set_before_there_were_changes_is_removed_by_one(record, reads):
    record.add(
        DirectiveSet(member=THE_NAME, kind=WITHIN_ITS_MAJOR_VERSION.name, by=CLIENT, at=NOON)
    )
    assert decided(reads) is Approval.A_DIRECTIVE
    record.add(directive(2, on=False))
    assert decided(reads) == THE_CLIENT_IS_ASKED


def test_rule_1_a_directive_turned_off_undoes_no_approval_in_the_record(record, reads):
    record.add(directive(1, on=True))
    flow = at_decide(reads, WITHIN_ITS_MAJOR_VERSION).flow
    flow.step()
    record.add(directive(2, on=False))

    assert flow.step().kind is StepKind.MOVED
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert APPROVED_BY.read(line.facts) is Approval.A_DIRECTIVE


def test_rule_1_house_rule_4_approves_a_restart_only_while_its_on(record, reads):
    assert decided(reads, RESTART) is Approval.A_HOUSE_RULE
    record.add(switch(4, 1, on=False))
    assert decided(reads, RESTART) is Outcome.NOTHING_NEEDED
    assert decided(reads, SECURITY_PATCH) is Approval.A_HOUSE_RULE
    record.add(switch(4, 2, on=True))
    assert decided(reads, RESTART) is Approval.A_HOUSE_RULE


@pytest.mark.parametrize("kind", [WITHIN_ITS_MAJOR_VERSION, RESTART], ids=lambda kind: kind.name)
def test_rule_1_a_record_that_cant_be_read_approves_nothing_and_asks_no_one(
    record, reads, cant_be_read, kind
):
    record.add(directive(1, on=True))
    cant_be_read()
    assert type(reads.read(THE_NAME.client, THE_NAME.name)) is Unread

    happening = at_decide(reads, kind)

    assert isinstance(happening.raised(), CouldntCheckError)
    assert [entry for entry in happening.flow.of(Called) if entry.stage is Stage.DECIDE] == []
