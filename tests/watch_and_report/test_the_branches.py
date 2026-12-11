"""D-141 and D-148: Watch and report deletes each round branch only while its head is still the
commit SDS wrote, and its done line names each branch and what happened to it."""

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.orchestrator.entries import Outcome
from tests.watch_and_report.conftest import (
    COMMIT,
    EARLIER_BASE,
    EARLIER_COMMIT,
    HEAD,
    AtWatch,
    branch,
    candidate,
    station,
)


def test_a_deleted_branch_is_named_as_deleted():
    _, returned = AtWatch().answer(station())

    assert returned.outcome is Outcome.DONE
    assert f"the round branch {branch(1)} was deleted" in returned.line


def test_a_branch_left_with_another_head_is_named_as_left_with_its_head():
    deletes = {branch(1): (BranchDelete.LEFT, HEAD)}

    _, returned = AtWatch().answer(station(deletes))

    assert returned.outcome is Outcome.DONE
    assert f"the round branch {branch(1)} was left" in returned.line
    assert HEAD in returned.line
    assert COMMIT in returned.line


def test_a_branch_already_gone_is_named_as_already_gone():
    deletes = {branch(1): (BranchDelete.ALREADY_GONE, None)}

    _, returned = AtWatch().answer(station(deletes))

    assert returned.outcome is Outcome.DONE
    assert f"the round branch {branch(1)} was already gone" in returned.line


def test_each_branch_is_named_in_one_line():
    at = AtWatch(made=[candidate(EARLIER_COMMIT, EARLIER_BASE), candidate()])
    deletes = {branch(1): (BranchDelete.LEFT, HEAD)}

    _, returned = at.answer(station(deletes))

    assert returned.outcome is Outcome.DONE
    assert f"the round branch {branch(1)} was left" in returned.line
    assert f"the round branch {branch(2)} was deleted" in returned.line


def test_the_same_record_gives_the_same_line():
    at = AtWatch()
    _, returned = at.answer(station())

    assert at.run() == returned
