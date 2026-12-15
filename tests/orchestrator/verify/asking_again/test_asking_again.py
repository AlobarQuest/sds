"""Verify asks a read again when the GitHub module itself couldn't check it, up to `TRIES` tries,
and only where the stage would otherwise raise couldn't check. Any other couldn't check raises by
name with no new call."""

import pytest

from sds.modules.github.answers import Read
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.propose.what_it_may_touch import ItemKind
from sds.verify import touched_files
from sds.verify.dependency_move import BASE_HOLDS_OLD, COMMIT_HOLDS_NEW, LOCKED_VERSIONS
from sds.verify.stage import FILES_READ
from tests.orchestrator.verify.asking_again.conftest import COULDNT_READ
from tests.orchestrator.verify.conftest import (
    APPROVED_FILE,
    BASE,
    COMMIT,
    FAILS,
    NEW,
    OFF_SETTING,
    OLD,
    candidate,
    files_answer,
    locked_answer,
)


def test_the_modules_couldnt_check_leads_to_the_next_try(asking):
    asking.read_by_try = {1: COULDNT_READ}
    flow = asking.to_the_check()
    assert flow.step().kind is StepKind.RAN
    assert [called.name for called in asking.files_calls()] == [FILES_READ, try_name(FILES_READ, 2)]
    assert asking.verify_lines() == []


def test_a_later_tries_passing_read_is_the_one_judged(asking):
    asking.read_by_try = {1: COULDNT_READ}
    flow = asking.to_the_check()
    flow.step()
    flow.step()
    assert asking.outcome() is Outcome.DONE
    [line] = asking.verify_lines()
    assert line.line.startswith(f"{touched_files.CHECK}: passed")


def test_after_its_last_try_the_files_read_raises_by_name_with_no_call(asking):
    asking.read = COULDNT_READ
    asking.to_the_check()
    asking.through_the_tries()
    assert touched_files.CHECK in str(asking.raised())
    assert touched_files.CHECK in str(asking.raised())
    assert len(asking.files_calls()) == TRIES
    assert len(asking.flow.module.placed) == TRIES + 1


UNREADABLE = {
    "not JSON": "the files are fine",
    "another base": files_answer([APPROVED_FILE], base="5" * 40),
    "another commit": files_answer([APPROVED_FILE], commit="5" * 40),
    "not there": '{"answer":"not there","base":"' + BASE + '","commit":"' + COMMIT + '"}',
}


@pytest.mark.parametrize("read", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_files_read_that_cant_be_read_is_never_asked_again(asking, read):
    asking.read = read
    asking.to_the_check()
    assert touched_files.CHECK in str(asking.raised())
    assert len(asking.files_calls()) == 1


@pytest.mark.parametrize("read", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_later_try_that_cant_be_read_raises_with_no_further_try(asking, read):
    asking.read_by_try = {1: COULDNT_READ, 2: read}
    flow = asking.to_the_check()
    flow.step()
    flow.step()
    assert touched_files.CHECK in str(asking.raised())
    assert len(asking.files_calls()) == 2


def test_a_failed_check_beside_the_modules_couldnt_check_fails_with_no_second_try(asking):
    asking.read = COULDNT_READ
    asking.kinds_check.found = FAILS
    asking.to_the_check()
    assert asking.outcome() is Outcome.FAILED
    assert len(asking.files_calls()) == 1


def test_a_failed_statement_beside_the_modules_couldnt_check_fails_too(asking):
    asking.read = COULDNT_READ
    asking.to_the_check(candidate(statement=((ItemKind.SETTING, OFF_SETTING),)))
    assert asking.outcome() is Outcome.FAILED
    assert len(asking.files_calls()) == 1


@pytest.mark.parametrize(
    ("at_base", "at_commit"), [(Read.COULDNT_CHECK, NEW), (OLD, Read.COULDNT_CHECK)]
)
def test_the_modules_couldnt_check_on_either_side_asks_the_locked_read_again(
    asking_locked, at_base, at_commit
):
    asking_locked.locked_by_try = {1: locked_answer(at_base, at_commit)}
    flow = asking_locked.to_the_checks()
    assert flow.step().kind is StepKind.RAN
    assert [called.name for called in asking_locked.locked_calls()] == [
        LOCKED_VERSIONS,
        try_name(LOCKED_VERSIONS, 2),
    ]
    flow.step()
    assert asking_locked.outcome() is Outcome.DONE


def test_after_its_last_try_the_locked_read_raises_by_name_with_no_call(asking_locked):
    asking_locked.at_commit = Read.COULDNT_CHECK
    asking_locked.to_the_checks()
    asking_locked.through_the_tries()
    raised = str(asking_locked.raised())
    assert COMMIT_HOLDS_NEW in raised
    assert BASE_HOLDS_OLD not in raised
    assert len(asking_locked.locked_calls()) == TRIES
    assert len(asking_locked.flow.module.placed) == TRIES + 2


LOCKED_UNREADABLE = {
    "not JSON": "the versions are fine",
    "another commit": locked_answer(commit="5" * 40),
    "another name": locked_answer(name="right-pad"),
}


@pytest.mark.parametrize("locked", LOCKED_UNREADABLE.values(), ids=LOCKED_UNREADABLE.keys())
def test_a_locked_read_that_cant_be_read_is_never_asked_again(asking_locked, locked):
    asking_locked.locked = locked
    asking_locked.to_the_checks()
    raised = str(asking_locked.raised())
    assert BASE_HOLDS_OLD in raised
    assert len(asking_locked.locked_calls()) == 1


@pytest.mark.parametrize("locked", LOCKED_UNREADABLE.values(), ids=LOCKED_UNREADABLE.keys())
def test_a_later_locked_try_that_cant_be_read_raises_with_no_further_try(asking_locked, locked):
    couldnt = locked_answer(at_commit=Read.COULDNT_CHECK)
    asking_locked.locked_by_try = {1: couldnt, 2: locked}
    flow = asking_locked.to_the_checks()
    flow.step()
    flow.step()
    assert BASE_HOLDS_OLD in str(asking_locked.raised())
    assert len(asking_locked.locked_calls()) == 2


def test_sides_from_different_tries_are_never_combined(asking_locked):
    """Each try has one side the module couldn't check, and the other side as approved. Taken
    together the tries would pass; each try alone couldn't check, so the last raises."""
    asking_locked.locked_by_try = {
        1: locked_answer(at_commit=Read.COULDNT_CHECK),
        2: locked_answer(at_base=Read.COULDNT_CHECK),
        3: locked_answer(at_base=Read.COULDNT_CHECK),
    }
    asking_locked.to_the_checks()
    asking_locked.through_the_tries()
    raised = str(asking_locked.raised())
    assert BASE_HOLDS_OLD in raised
    assert COMMIT_HOLDS_NEW not in raised


def test_with_both_reads_the_modules_couldnt_check_the_files_read_is_asked_first(asking_locked):
    asking_locked.read_by_try = {1: COULDNT_READ}
    asking_locked.locked_by_try = {1: locked_answer(at_commit=Read.COULDNT_CHECK)}
    flow = asking_locked.to_the_checks()
    assert flow.step().kind is StepKind.RAN
    assert len(asking_locked.files_calls()) == 2
    assert len(asking_locked.locked_calls()) == 1
    flow.step()
    assert flow.step().kind is StepKind.RAN
    assert len(asking_locked.locked_calls()) == 2
    flow.step()
    assert asking_locked.outcome() is Outcome.DONE
