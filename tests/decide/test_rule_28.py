"""Rule 28, an answer's part: an answer is only added. Its key is its version's number, so the
record itself refuses a second, different answer to one version."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer, Answered, ConflictError
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION


def answered(flow, number=1):
    return Answered(
        work=flow.work,
        stage=Stage.DECIDE,
        round=1,
        by=flow.client,
        at=flow.now,
        number=number,
        fingerprint=fingerprint(VERSION),
        answer=Answer.APPROVE,
    )


def test_rule_28_an_answer_is_keyed_by_its_versions_number(flow):
    entry = answered(flow, 3)
    assert (entry.key.stage, entry.key.round, entry.key.name) == (Stage.DECIDE, 1, "3")
    assert answered(flow, 1).key != answered(flow, 2).key


@pytest.mark.parametrize(
    "changed",
    [
        {"answer": Answer.REFUSE},
        {"reason": "a reason"},
        {"by": Actor(ActorKind.PERSON_AT_THE_CLIENT, "another login")},
    ],
)
def test_rule_28_a_different_answer_to_the_same_version_is_refused(at_decide, changed):
    at_decide.record.add(answered(at_decide))
    before = list(at_decide.record.kept)
    with pytest.raises(ConflictError):
        at_decide.record.add(replace(answered(at_decide), **changed))
    assert at_decide.record.kept == before


def test_rule_28_the_same_answer_again_adds_nothing(at_decide):
    at_decide.record.add(answered(at_decide))
    before = list(at_decide.record.kept)
    at_decide.record.add(replace(answered(at_decide), at=at_decide.now.replace(year=2027)))
    assert at_decide.record.kept == before


def test_rule_28_the_path_removes_nothing_and_changes_nothing(at_decide, answer):
    before = list(at_decide.record.kept)
    answer()
    assert at_decide.record.kept[: len(before)] == before
