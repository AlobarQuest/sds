"""Rule 11 at Propose: the draft read's entry names who acted, the model whose reply it read, or the
size check by its module's name. A module writes a proposal version only for work that came in
because something happened, so its version holds that work's kind of change."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden, Proposed
from sds.orchestrator.stages import Stage
from sds.propose.stage import SIZE_CHECK
from sds.record.samples import MODULE, NOON, VERSION
from tests.orchestrator.propose.conftest import flag, items, reply, run_past_the_reply


def test_rule_11_a_proposal_version_is_by_the_model_that_replied(flow, drafting):
    drafting()
    run_past_the_reply(flow)
    flow.step()
    [proposed] = flow.of(Proposed)
    assert proposed.by == flow.model_actor


def test_rule_11_a_flag_is_by_the_model_that_replied(flow, drafting):
    drafting(flag(CaseForTheWarden.NOT_OFFERED.value))
    run_past_the_reply(flow)
    flow.step()
    [came] = flow.of(CameToTheWarden)
    assert came.by == flow.model_actor


def test_rule_11_too_big_is_by_the_size_check_a_module(flow, drafting):
    drafting(reply(may_touch=items(flow.size_limit + 1)))
    run_past_the_reply(flow)
    step = flow.step()
    [came] = flow.of(CameToTheWarden)
    assert came.by == SIZE_CHECK
    assert SIZE_CHECK.kind is ActorKind.MODULE
    assert SIZE_CHECK.name in step.reason


@pytest.mark.parametrize("draft", [reply(), flag(CaseForTheWarden.TOO_VAGUE.value)])
def test_rule_11_the_reply_is_by_the_model_whatever_it_said(flow, drafting, draft):
    drafting(draft)
    run_past_the_reply(flow)
    flow.step()
    assert {entry.by for entry in flow.of(Proposed) + flow.of(CameToTheWarden)} == {
        flow.model_actor
    }


def _by_a_module(version):
    return Proposed(
        work="w", stage=Stage.PROPOSE, round=1, by=MODULE, at=NOON, number=1, version=version
    )


def test_rule_11_a_module_writes_a_version_that_holds_a_kind():
    entry = _by_a_module(replace(VERSION, kind="kind-made-up"))
    assert (entry.by, entry.version.kind) == (MODULE, "kind-made-up")


def test_rule_11_a_version_by_a_module_with_no_kind_is_refused_and_repeats_nothing():
    words = "words-of-a-refused-version"
    version = replace(VERSION, restatement=words, what_would_change=words)
    with pytest.raises(ValueError, match="by a module holds") as refused:
        _by_a_module(version)
    assert words not in str(refused.value)
