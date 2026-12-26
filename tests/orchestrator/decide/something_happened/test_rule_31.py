"""Rule 31 at Decide, for work that came in because something happened: what covers the stored
version's kind approves it, the record says it's a machine's approval and what kind, and the line
names the version, its fingerprint, and what covered it. The client's approval after Decide's call
is recorded as the client's, even when a directive covers by then."""

import pytest

from sds.intake.answers import STORED
from sds.members_and_directives.house_rules import TurnedOff
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from tests.orchestrator.decide.conftest import (
    KIND,
    OTHER_KIND,
    THE_MEMBER,
    Reads,
    directive,
    known,
)


def decide_line(flow):
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    return line


def test_rule_31_a_covering_directive_approves_and_the_line_names_the_fingerprint(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive()]))))
    assert flow.step().kind is StepKind.RAN
    line = decide_line(flow)
    computed = fingerprint(happening.stored().version)
    assert (line.outcome, APPROVED_BY.read(line.facts)) == (Outcome.DONE, Approval.A_DIRECTIVE)
    assert line.facts == (APPROVED_BY.said(Approval.A_DIRECTIVE),)
    assert f"proposal version 1 ({computed})" in line.line
    assert KIND.name in line.line
    assert flow.person.placed == []


def test_rule_31_a_covering_house_rule_approves_and_the_line_names_its_number(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known(house_rules={7: {KIND}}))))
    flow.step()
    line = decide_line(flow)
    assert APPROVED_BY.read(line.facts) is Approval.A_HOUSE_RULE
    assert "house rule 7" in line.line
    assert f"({fingerprint(happening.stored().version)})" in line.line


def test_rule_31_when_a_directive_and_a_house_rule_both_cover_its_a_house_rules(happening):
    known_of = known([directive()], house_rules={7: {KIND}, 1: {KIND}})
    flow = happening.to_decide(Reads((THE_MEMBER, known_of)))
    flow.step()
    line = decide_line(flow)
    assert line.facts == (APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    assert KIND.name in line.line
    assert "house rule 1" in line.line and "house rule 7" in line.line


def test_rule_31_a_directive_for_another_kind_covers_nothing(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive(OTHER_KIND)]))))
    flow.step()
    assert [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE] == []
    assert flow.step().kind is StepKind.WAITING


def test_rule_31_a_house_rule_turned_off_approves_nothing_and_the_line_names_it(happening):
    known_of = known(house_rules={4: {KIND}}, turned_off=[TurnedOff(THE_MEMBER, 4)])
    flow = happening.to_decide(Reads((THE_MEMBER, known_of)))
    flow.step()
    line = decide_line(flow)
    assert (line.outcome, line.facts) == (Outcome.NOTHING_NEEDED, ())
    assert "house rule 4 is switched off" in line.line
    assert f"({fingerprint(happening.stored().version)})" in line.line
    assert flow.person.placed == []


@pytest.mark.parametrize("covers", ["directive", "house rule"])
def test_rule_31_the_line_holds_nothing_of_the_fact(happening, covers):
    known_of = known([directive()]) if covers == "directive" else known(house_rules={3: {KIND}})
    flow = happening.to_decide(Reads((THE_MEMBER, known_of)))
    flow.step()
    line = decide_line(flow).line
    version = happening.stored().version
    for told in (version.restatement, version.what_would_change, version.what_the_client_sees):
        assert told not in line


def test_rule_31_the_clients_approval_after_the_call_is_the_clients_when_a_directive_covers_later(
    happening,
):
    reads = Reads((THE_MEMBER, known([directive(OTHER_KIND)])))
    flow = happening.to_the_call(reads)
    reads.answer = (THE_MEMBER, known([directive()]))
    assert happening.answer() == STORED
    flow.step()
    line = decide_line(flow)
    assert line.facts == (APPROVED_BY.said(Approval.THE_CLIENT),)
    assert line.line == "the client approved proposal version 1"
