"""Rule 34: Make can't change what Verify checks. What Make made holds the candidate and nothing
that picks or tunes a check, and a model can't write it. A model at Make runs only the commands its
work allows."""

from dataclasses import fields
from datetime import UTC, datetime

import pytest

from sds.checks.result import Answer
from sds.make.candidate import Candidate
from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands, check
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Made
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind

MODULE = Actor(ActorKind.MODULE, "module-1")
CANDIDATE = Candidate(statement=((ItemKind.DATABASE, "app"),))
AT = datetime(2026, 1, 1, tzinfo=UTC)
WORK_ALLOWS = AllowedCommands(
    (AllowedCommand(("npm", "test"), paths=False), AllowedCommand(("npx", "prettier"), paths=True))
)


def names(kind: type) -> list[str]:
    return [field.name for field in fields(kind)]


def test_rule_34_it_holds_the_candidate_and_nothing_more():
    assert names(Made) == [*names(Entry), "candidate"]


def test_rule_34_the_candidate_holds_its_commit_base_and_statement_and_nothing_more():
    assert names(Candidate) == ["commit", "base", "statement"]


def test_rule_34_a_model_cant_write_it():
    assert ActorKind.MODEL not in Made.by_whom


@pytest.mark.parametrize("candidate", [None, CANDIDATE.content(), CANDIDATE.statement])
def test_rule_34_it_holds_a_candidate_and_nothing_in_its_place(candidate):
    with pytest.raises(ValueError, match="holds a candidate"):
        Made(work="work-1", stage=Stage.MAKE, round=1, by=MODULE, at=AT, candidate=candidate)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.MAKE])
def test_rule_34_it_is_written_at_make_and_at_no_other_stage(stage):
    with pytest.raises(ValueError, match="written at Make"):
        Made(work="work-1", stage=stage, round=1, by=MODULE, at=AT, candidate=CANDIDATE)


@pytest.mark.parametrize(
    "asked",
    [
        ("npm", "install", "left-pad"),
        ("npm", "test", "--", "--config=other.js"),
        ("npx", "prettier", "--config", "other.json", "src/a.js"),
        ("sh", "-c", "npm test"),
    ],
)
def test_rule_34_a_command_the_work_does_not_allow_is_refused(asked):
    checked = check(WORK_ALLOWS, asked)
    assert checked.result.answer is Answer.FAILED
    assert checked.command is None


@pytest.mark.parametrize("asked", [("npm", "test"), ("npx", "prettier", "src/a.js", "b.js")])
def test_rule_34_a_command_the_work_allows_is_allowed(asked):
    checked = check(WORK_ALLOWS, asked)
    assert checked.result.answer is Answer.PASSED
    assert checked.command == asked
