"""A rollback's answer holds only what its answer gives, and is never read as true or false."""

import pytest

from sds.modules.github.revert_answers import Revert, RevertAnswer, Why

COMMIT = "7" * 40
TREE = "e" * 40


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Revert.DONE, "commit": COMMIT},
        {"answer": Revert.DONE, "tree": TREE},
        {"answer": Revert.ALREADY_THERE, "commit": COMMIT, "tree": TREE},
        {"answer": Revert.ALREADY_THERE},
        {"answer": Revert.DONE, "commit": "7" * 39, "tree": TREE},
        {"answer": Revert.DONE, "commit": COMMIT, "tree": "E" * 40},
        {"answer": Revert.DONE, "commit": COMMIT, "tree": TREE, "reason": "x"},
        {"answer": Revert.REFUSED, "reason": "x"},
        {"answer": Revert.REFUSED, "why": Why.BRANCH_MOVED},
        {"answer": Revert.REFUSED, "why": "moved", "reason": "x"},
        {"answer": Revert.COULDNT_CHECK},
        {"answer": Revert.COULDNT_CHECK, "reason": "x", "why": Why.GITHUB},
        {"answer": Revert.REFUSED, "why": Why.BRANCH_MOVED, "reason": "x", "githubs_reason": "y"},
        {"answer": Revert.REFUSED, "why": Why.GITHUB, "reason": "x", "githubs_reason": "a\nb"},
        {"answer": "done", "commit": COMMIT, "tree": TREE},
    ],
)
def test_an_answer_holds_only_what_it_gives(fields):
    with pytest.raises(ValueError):
        RevertAnswer("asked", **fields)


def test_githubs_refusal_may_hold_githubs_reason():
    answer = RevertAnswer(
        "asked", Revert.REFUSED, why=Why.GITHUB, reason="x", githubs_reason="Protected"
    )
    assert answer.githubs_reason == "Protected"


@pytest.mark.parametrize(
    "value", [Revert.DONE, RevertAnswer("asked", Revert.COULDNT_CHECK, reason="x")]
)
def test_an_answer_is_never_read_as_true_or_false(value):
    with pytest.raises(TypeError):
        bool(value)
