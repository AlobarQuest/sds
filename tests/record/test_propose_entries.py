"""The record keeps Propose's breakdown of a version into tasks, and each try of a model's draft
that wasn't used, and gives each back equal. Neither is part of the proposal version's row."""

import pytest

from sds.orchestrator.entries import BrokenDown, ConflictError, DraftTried, Proposed
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.propose.refusals import Refusal
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from sds.record.samples import INSTANCE, MODEL, NOON, VERSION, WARDEN
from tests.orchestrator.conftest import InMemoryRecord

TASKS = ("Add the page.", "Link it from the menu.")


def broken_down(work, tasks=TASKS, number=1, by=MODEL, stage=Stage.PROPOSE):
    return BrokenDown(work=work, stage=stage, round=1, by=by, at=NOON, number=number, tasks=tasks)


def tried(
    work,
    number=1,
    reason: Refusal | None = Refusal.NOT_A_DRAFT,
    cost=3,
    by=MODEL,
    stage=Stage.PROPOSE,
):
    return DraftTried(
        work=work, stage=stage, round=1, by=by, at=NOON, number=number, cost=cost, reason=reason
    )


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


@pytest.mark.parametrize("by", [MODEL, WARDEN])
def test_a_breakdown_comes_back_as_kept(either, work, by):
    entry = broken_down(work, by=by)
    either.add(entry)
    assert list(either.entries(work)) == [entry]


def test_a_breakdowns_body_is_its_tasks_and_its_name_the_versions_number(work):
    row = row_of(broken_down(work, number=2))
    assert (row["name"], row["body"]) == ("2", {"tasks": list(TASKS)})


def test_the_versions_row_and_fingerprint_hold_no_tasks(work):
    proposed = Proposed(
        work=work, stage=Stage.PROPOSE, round=1, by=MODEL, at=NOON, number=1, version=VERSION
    )
    assert row_of(proposed)["body"] == VERSION.content()
    assert not any(task in str(row_of(proposed)) for task in TASKS)
    assert fingerprint(proposed.version) == fingerprint(VERSION)


def test_the_same_breakdown_again_adds_nothing_and_other_tasks_conflict(either, work):
    either.add(broken_down(work))
    either.add(broken_down(work))
    with pytest.raises(ConflictError):
        either.add(broken_down(work, tasks=("Something else.",)))
    assert list(either.entries(work)) == [broken_down(work)]


@pytest.mark.parametrize(
    "tasks", [(), ["a list"], ("twice", "twice"), (" ",), (7,), "one text"], ids=repr
)
def test_a_breakdown_is_one_or_more_texts_each_given_once(work, tasks):
    with pytest.raises(ValueError, match="task"):
        broken_down(work, tasks=tasks)


def test_a_breakdown_is_by_a_model_or_the_warden_at_propose(work):
    with pytest.raises(ValueError, match="can't be by"):
        broken_down(work, by=INSTANCE)
    with pytest.raises(ValueError, match="at Propose"):
        broken_down(work, stage=Stage.MAKE)


@pytest.mark.parametrize("reason", [*Refusal, None])
def test_a_try_comes_back_as_kept(either, work, reason):
    entry = tried(work, reason=reason)
    either.add(entry)
    assert list(either.entries(work)) == [entry]


def test_a_tries_body_is_its_cost_and_why_and_its_name_its_number(work):
    row = row_of(tried(work, number=2, cost=4))
    assert (row["name"], row["body"]) == ("2", {"cost": 4, "reason": Refusal.NOT_A_DRAFT.value})


def test_a_used_tries_body_has_a_null_reason(work):
    assert row_of(tried(work, reason=None))["body"] == {"cost": 3, "reason": None}


def test_a_tries_row_whose_reason_isnt_a_refusal_cant_be_read(work):
    row = row_of(tried(work)) | {"number": 1, "body": {"cost": 3, "reason": "the model said so"}}
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row)
    assert "the model said so" not in str(refused.value)


def test_a_try_again_under_its_number_adds_nothing_and_another_conflicts(either, work):
    either.add(tried(work))
    either.add(tried(work))
    with pytest.raises(ConflictError):
        either.add(tried(work, reason=Refusal.WRONG_SHAPE))
    either.add(tried(work, number=2))
    assert [entry.number for entry in either.entries(work)] == [1, 2]


@pytest.mark.parametrize(
    "changed",
    [{"number": 0}, {"cost": -1}, {"cost": 1.5}, {"reason": Refusal.NOT_A_DRAFT.value}],
    ids=["number", "negative cost", "cost not whole", "reason as text"],
)
def test_a_try_holds_a_number_a_cost_and_a_refusal(work, changed):
    with pytest.raises(ValueError):
        tried(work, **changed)


def test_a_try_is_by_a_model_at_propose(work):
    with pytest.raises(ValueError, match="can't be by"):
        tried(work, by=WARDEN)
    with pytest.raises(ValueError, match="at Propose"):
        tried(work, stage=Stage.MAKE)
