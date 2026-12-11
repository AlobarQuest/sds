"""D-153: the second close is a `Closed` at Watch and report that holds that stage's account. Its
name is one fixed text, so it never shares a key with a first close."""

import pytest

from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.conftest import START

ACCOUNT = "Watch and report left no round branch"


def closed(stage=Stage.WATCH_AND_REPORT, account: str | None = ACCOUNT, second=True):
    return Closed(
        work="work-1",
        stage=stage,
        round=1,
        by=WHO_CLOSED,
        at=START,
        account=account,
        second=second,
    )


def test_a_first_and_a_second_close_at_one_place_have_different_keys():
    first, second = closed(second=False), closed()
    assert (first.name, second.name) == ("", "second")
    assert first.key != second.key
    assert first != second


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY, Stage.RELEASE])
def test_a_second_close_is_only_at_watch_and_report(stage):
    with pytest.raises(ValueError, match="Watch and report"):
        closed(stage=stage)


def test_a_second_close_holds_its_account():
    with pytest.raises(ValueError, match="account"):
        closed(account=None)


@pytest.mark.parametrize("second", [1, "yes", None])
def test_whether_its_the_second_close_is_true_or_false(second):
    with pytest.raises(ValueError, match="second"):
        closed(second=second)
