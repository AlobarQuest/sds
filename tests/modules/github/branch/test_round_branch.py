"""A round's branch: named by the work's name outside the record and the round, in one home, and
always a branch's name."""

import hashlib
from datetime import UTC, datetime

import pytest

from sds.modules.github.branch_deleter import a_round_branch
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.repository import a_branch
from sds.orchestrator.work_name import work_name

STARTED = datetime(2026, 12, 18, 20, 47, 0, 123456, tzinfo=UTC)
WORK = work_name("add a request", STARTED)


def test_the_same_work_and_round_give_the_same_name():
    assert round_branch(WORK, 2) == round_branch(work_name("add a request", STARTED), 2)


def test_the_name_is_the_works_fingerprint_and_the_round():
    digest = hashlib.sha256(WORK.encode()).hexdigest()[:20]
    assert round_branch(WORK, 3) == f"sds/{digest}/round-3"


def test_another_round_gives_another_name():
    assert round_branch(WORK, 1) != round_branch(WORK, 2)


def test_another_work_gives_another_name():
    assert round_branch(WORK, 1) != round_branch(work_name("add another request", STARTED), 1)


def test_a_work_recreated_under_the_same_id_gives_another_name():
    recreated = work_name("add a request", datetime(2026, 12, 19, 8, 0, tzinfo=UTC))
    assert round_branch(recreated, 1) != round_branch(WORK, 1)


def test_the_branch_delete_takes_the_name_and_still_refuses_any_other():
    assert a_round_branch(round_branch(WORK, 1)) == round_branch(WORK, 1)
    with pytest.raises(ValueError):
        a_round_branch(f"sds/{WORK}/round-1")


@pytest.mark.parametrize(
    "work",
    [
        "member/fact: a/b",
        "a request with spaces",
        "..",
        "-starts with a hyphen",
        "~^:?*[\\",
        "ünïcode work",
        "refs/heads/main",
    ],
)
def test_any_work_gives_a_valid_branch_name(work):
    name = round_branch(work_name(work, STARTED), 1)
    assert a_branch(name) == name
    assert name.count("/") == 2


@pytest.mark.parametrize("given", [("", 1), (None, 1), (WORK, 0), (WORK, True), (WORK, 1.5)])
def test_a_work_or_round_of_the_wrong_shape_is_refused(given):
    with pytest.raises(ValueError):
        round_branch(*given)
