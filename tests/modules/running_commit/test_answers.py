"""A read's answer has two values and can't be read as true or false (build quality 2)."""

import pytest

from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from tests.modules.running_commit.conftest import COMMIT


@pytest.mark.parametrize("answer", list(Report))
def test_a_report_cant_be_read_as_true_or_false(answer):
    with pytest.raises(TypeError):
        bool(answer)


@pytest.mark.parametrize(
    "answer",
    [
        RunningCommitAnswer(Report.REPORTED, commit=COMMIT),
        RunningCommitAnswer(Report.COULDNT_CHECK, reason="a reason"),
    ],
)
def test_an_answer_cant_be_read_as_true_or_false(answer):
    with pytest.raises(TypeError):
        bool(answer)


@pytest.mark.parametrize(
    "given",
    [
        {"answer": Report.REPORTED},
        {"answer": Report.REPORTED, "commit": COMMIT, "reason": "a reason"},
        {"answer": Report.REPORTED, "commit": COMMIT.upper()},
        {"answer": Report.REPORTED, "commit": COMMIT[:7]},
        {"answer": Report.COULDNT_CHECK},
        {"answer": Report.COULDNT_CHECK, "reason": "   "},
        {"answer": Report.COULDNT_CHECK, "commit": COMMIT, "reason": "a reason"},
        {"answer": Report.COULDNT_CHECK, "commit": "not a commit", "reason": "a reason"},
        {"answer": "reported", "commit": COMMIT},
    ],
)
def test_an_answer_of_the_wrong_shape_is_refused(given):
    with pytest.raises(ValueError):
        RunningCommitAnswer(**given)
