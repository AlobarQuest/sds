"""The conveyor writes the proposal version of work a fact starts, from the declared text and the
fact's values, and Propose's stage is then done."""

from dataclasses import replace

from sds.intake.kinds_of_fact import KindOfFact
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Proposed, StageLine
from sds.orchestrator.stages import Stage
from sds.propose.proposal_texts import ProposalText, ProposalTexts
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.orchestrator.propose.fact.conftest import CHANGE, CLIENT, KIND, MEMBER, TEXT


def test_one_step_adds_one_proposal_version_by_the_reporting_module(fact_flow):
    assert fact_flow.step().kind is StepKind.RAN
    [proposed] = fact_flow.of(Proposed)
    assert (proposed.stage, proposed.round, proposed.number) == (Stage.PROPOSE, 1, 1)
    assert proposed.by == fact_flow.happened.by
    version = proposed.version
    assert version.kind == CHANGE
    assert version.restatement == "Update fastjson to 2.4.1."
    assert version.what_would_change == "The pin of fastjson moves to 2.4.1."
    assert version.what_the_client_sees == "fastjson at 2.4.1."
    assert version.may_touch == WhatItMayTouch(
        ((ItemKind.FILE_PATH, "pyproject.toml"), (ItemKind.SETTING, "fastjson version"))
    )
    assert (version.client, version.member) == (CLIENT, MEMBER)
    assert (version.breaks_asked_for, version.follow_ups) == ((), ())


def test_no_call_is_placed_and_no_model_is_asked(fact_flow):
    fact_flow.step()
    fact_flow.step()
    assert fact_flow.of(Called) == []
    assert fact_flow.model.placed == []


def test_the_next_step_gives_proposes_done_line(fact_flow):
    fact_flow.step()
    assert fact_flow.step().kind is StepKind.RAN
    [line] = [entry for entry in fact_flow.of(StageLine) if entry.stage is Stage.PROPOSE]
    assert line.outcome is Outcome.DONE
    assert line.line == "proposal version 1 is in the record"


def test_the_member_is_read_by_the_work_s_client_and_member(fact_flow):
    fact_flow.step()
    [member] = fact_flow.members.read
    assert (member.client, member.name) == (CLIENT, MEMBER)


def test_the_kind_is_the_happened_s_even_when_the_declared_rule_now_gives_another(fact_flow):
    changed = KindOfFact(
        name=KIND.name,
        values=KIND.values,
        rule=lambda values: KindOfChange("another kind of change"),
    )
    fact_flow.facts = Declared("kind of fact", (changed,))
    fact_flow.texts = ProposalTexts(
        (TEXT, replace(TEXT, change="another kind of change", restatement="Another."))
    )
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    assert proposed.version.kind == CHANGE
    assert proposed.version.restatement == "Update fastjson to 2.4.1."


def test_only_the_pair_s_text_is_used(fact_flow):
    other = ProposalText(
        fact="another kind of fact",
        change=CHANGE,
        restatement="Not this one.",
        what_would_change="Not this one.",
        what_the_client_sees="Not this one.",
        may_touch=TEXT.may_touch,
    )
    fact_flow.texts = ProposalTexts((other, TEXT))
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    assert proposed.version.restatement == "Update fastjson to 2.4.1."
