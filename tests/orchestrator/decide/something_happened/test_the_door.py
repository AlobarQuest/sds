"""Decide at the door "something happened": what it raises by name in place of an outcome. Each
error adds no line and makes no call."""

import pytest

from sds.decide.stage import (
    AnsweredAtThisDoorError,
    CouldntCheckError,
    UndeclaredKindError,
    VersionNotOfTheDoorError,
)
from sds.members_and_directives.coverage import Known, Unread
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.entries import Called, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import ScriptedStage
from tests.orchestrator.decide.conftest import (
    KIND,
    OTHER_KIND,
    THE_MEMBER,
    Reads,
    directive,
    known,
)


def nothing_added(flow):
    decided = [e for e in (*flow.of(StageLine), *flow.of(Called)) if e.stage is Stage.DECIDE]
    return decided == [] and flow.person.placed == []


def test_decides_own_reader_is_couldnt_check(happening):
    flow = happening.to_decide()
    error = happening.raised()
    assert isinstance(error, CouldntCheckError)
    assert "no directives are stored" in str(error)
    assert nothing_added(flow)


@pytest.mark.parametrize("part", ["directives", "house_rule_kinds", "turned_off"])
def test_a_part_of_whats_known_that_cant_be_read_is_couldnt_check(happening, part):
    whole = known([directive()], house_rules={7: {KIND}})
    parts = {
        "directives": whole.directives,
        "house_rule_kinds": whole.house_rule_kinds,
        "turned_off": whole.turned_off,
    }
    parts[part] = Unread("the store didn't answer")
    flow = happening.to_decide(Reads((THE_MEMBER, Known(**parts))))
    error = happening.raised()
    assert isinstance(error, CouldntCheckError)
    assert "the store didn't answer" in str(error)
    assert nothing_added(flow)


def test_a_reader_that_answers_unread_is_couldnt_check(happening):
    flow = happening.to_decide(Reads(Unread("the store is down")))
    error = happening.raised()
    assert isinstance(error, CouldntCheckError)
    assert "the store is down" in str(error)
    assert nothing_added(flow)


@pytest.mark.parametrize(
    "member",
    [
        Member("another-member", THE_MEMBER.client),
        Member(THE_MEMBER.name, Client("another-client", "an-identification")),
    ],
)
def test_a_member_that_isnt_the_versions_is_couldnt_check(happening, member):
    """What covers is read for the member it's given, so a directive of another member's that the
    reader gives back with it would cover."""
    flow = happening.to_decide(Reads((member, known([directive(member=member)]))))
    error = happening.raised()
    assert isinstance(error, CouldntCheckError)
    assert "member" in str(error)
    assert nothing_added(flow)


@pytest.mark.parametrize("answer", [None, (THE_MEMBER,), (THE_MEMBER, "what's known"), "member"])
def test_a_reader_that_answers_in_another_shape_is_couldnt_check(happening, answer):
    flow = happening.to_decide(Reads(answer))
    error = happening.raised()
    assert isinstance(error, CouldntCheckError)
    assert nothing_added(flow)


def test_a_kind_that_isnt_declared_raises_by_name(happening):
    reads = Reads((THE_MEMBER, known(house_rules={rule.number: {KIND} for rule in HOUSE_RULES})))
    flow = happening.to_decide(reads, kinds=frozenset({OTHER_KIND}))
    error = happening.raised()
    assert isinstance(error, UndeclaredKindError)
    assert KIND.name in str(error)
    assert reads.asked == []
    assert nothing_added(flow)


@pytest.mark.parametrize("by", ["model_actor", "warden"])
def test_a_version_not_by_a_module_at_this_door_raises_by_name(happening, by):
    flow = happening.flow
    writer = getattr(flow, by)
    proposed = happening.version(by=writer, kind=None)
    reads = Reads((THE_MEMBER, known([directive()])))
    happening.to_decide(reads, proposed=proposed)
    error = happening.raised()
    assert isinstance(error, VersionNotOfTheDoorError)
    assert f"proposal version 1 is by {writer.kind.value}, and the work came in because" in str(
        error
    )
    assert reads.asked == []
    assert nothing_added(flow)


def test_a_version_by_a_module_at_the_door_someone_asked_raises_by_name(happening):
    flow = happening.flow
    flow.stages[Stage.INTAKE] = ScriptedStage(Stage.INTAKE)
    reads = Reads((THE_MEMBER, known([directive()])))
    happening.to_decide(reads)
    error = happening.raised()
    assert isinstance(error, VersionNotOfTheDoorError)
    assert "is by a module, and the work came in because someone asked" in str(error)
    assert reads.asked == []
    assert nothing_added(flow)


@pytest.mark.parametrize("covered", [True, False])
def test_an_answer_at_this_door_before_the_stage_runs_raises_by_name(happening, covered):
    kind = KIND if covered else OTHER_KIND
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive(kind)]))))
    flow.record.add(happening.answered())
    error = happening.raised()
    assert isinstance(error, AnsweredAtThisDoorError)
    assert nothing_added(flow)


def test_an_answer_at_this_door_after_the_call_raises_by_name(happening):
    """The answer ends the call, so the next step runs the stage again, and it raises."""
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive(OTHER_KIND)]))))
    flow.step()
    flow.step()
    flow.record.add(happening.answered())
    error = happening.raised()
    assert isinstance(error, AnsweredAtThisDoorError)
    assert [e for e in flow.of(StageLine) if e.stage is Stage.DECIDE] == []
