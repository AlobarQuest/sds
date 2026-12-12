"""`revert_written`: where the rollback stood when the work was given out as stuck, told by the step
of the rollback's chain the stuck call names, under its name in the round, by any try's name. A
name it can't place, and a written step whose rollback wrote no revert, raise by name."""

import pytest

from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.revert import REVERT, UnplacedStuckError, revert_written
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.watch_and_report.conftest import REVERT_COMMIT
from tests.watch_and_report.stuck.conftest import (
    STUCK,
    after_retry,
    moved_head,
    refused_deploy,
    refused_revert,
    retry,
)


@pytest.mark.parametrize("way", STUCK)
def test_each_way_to_stuck_is_placed(way):
    build, name = STUCK[way]
    expected = None if name == REVERT else REVERT_COMMIT
    assert revert_written(build().given(), name) == expected


@pytest.mark.parametrize("number", range(2, TRIES + 1))
@pytest.mark.parametrize("name", [REVERT_HEAD, REVERT_DEPLOY])
def test_a_later_try_of_the_head_read_or_the_deploy_is_written(name, number):
    assert revert_written(refused_deploy().given(), try_name(name, number)) == REVERT_COMMIT


def test_a_later_try_of_the_rollback_isnt_written():
    assert revert_written(refused_revert().given(), try_name(REVERT, TRIES)) is None


def test_after_a_retry_of_the_rollback_its_new_name_isnt_written():
    at = retry(refused_revert(), REVERT)
    assert revert_written(at.given(), after_retry(REVERT, 1)) is None


@pytest.mark.parametrize("name", [REVERT_HEAD, REVERT_DEPLOY])
def test_after_a_retry_of_the_head_the_new_names_are_written(name):
    at = retry(moved_head(), REVERT_HEAD)
    assert revert_written(at.given(), after_retry(name, 1)) == REVERT_COMMIT


@pytest.mark.parametrize(
    "name",
    [
        REVERT_HEAD,
        REVERT_READ,
        "made-up call",
        try_name(REVERT, 2) + ", try 2",
        after_retry(REVERT_HEAD, 2),
    ],
)
def test_a_name_it_cant_place_raises_by_name(name):
    at = retry(moved_head(), REVERT_HEAD)
    with pytest.raises(
        UnplacedStuckError,
        match="^work-1: the call the work is stuck on has no place in the rollback's chain$",
    ):
        revert_written(at.given(), name)


def test_a_written_step_whose_rollback_was_refused_raises_by_name():
    with pytest.raises(UnplacedStuckError):
        revert_written(refused_revert().given(), REVERT_HEAD)
