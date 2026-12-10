"""A round's branch: named by the work and the round, in one home, and always a branch's name."""

import hashlib

import pytest

from sds.modules.github.branch_writer import round_branch
from sds.modules.github.repository import a_branch


def test_the_same_work_and_round_give_the_same_name():
    assert round_branch("add a request", 2) == round_branch("add a request", 2)


def test_the_name_is_the_works_fingerprint_and_the_round():
    digest = hashlib.sha256(b"add a request").hexdigest()[:20]
    assert round_branch("add a request", 3) == f"sds/{digest}/round-3"


def test_another_round_gives_another_name():
    assert round_branch("add a request", 1) != round_branch("add a request", 2)


def test_another_work_gives_another_name():
    assert round_branch("add a request", 1) != round_branch("add another request", 1)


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
    name = round_branch(work, 1)
    assert a_branch(name) == name
    assert name.count("/") == 2


@pytest.mark.parametrize("given", [("", 1), (None, 1), ("work", 0), ("work", True), ("work", 1.5)])
def test_a_work_or_round_of_the_wrong_shape_is_refused(given):
    with pytest.raises(ValueError):
        round_branch(*given)
