"""A branch delete's answer holds what its answer says, and nothing else."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer

HEAD = "6" * 40


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": BranchDelete.DELETED, "head": HEAD},
        {"answer": BranchDelete.DELETED, "reason": "why"},
        {"answer": BranchDelete.ALREADY_GONE, "head": HEAD},
        {"answer": BranchDelete.LEFT},
        {"answer": BranchDelete.LEFT, "head": "main"},
        {"answer": BranchDelete.LEFT, "head": HEAD, "reason": "why"},
        {"answer": BranchDelete.COULDNT_CHECK},
        {"answer": BranchDelete.COULDNT_CHECK, "reason": "why", "head": HEAD},
        {"answer": "deleted"},
        {"answer": BranchDelete.DELETED, "asked": None},
    ],
)
def test_an_answer_of_another_shape_is_refused(fields):
    with pytest.raises(ValueError):
        DeleteAnswer(**({"asked": "made-up"} | fields))


def test_each_answer_of_its_own_shape_is_made():
    assert DeleteAnswer("made-up", BranchDelete.DELETED).head is None
    assert DeleteAnswer("made-up", BranchDelete.ALREADY_GONE).reason == ""
    assert DeleteAnswer("made-up", BranchDelete.LEFT, head=HEAD).head == HEAD
    assert DeleteAnswer("made-up", BranchDelete.COULDNT_CHECK, reason="why").reason == "why"


def test_an_answer_is_compared_with_is():
    with pytest.raises(TypeError):
        bool(BranchDelete.DELETED)
    with pytest.raises(TypeError):
        bool(DeleteAnswer("made-up", BranchDelete.DELETED))
