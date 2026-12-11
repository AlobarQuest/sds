"""D-153: the second close is a `Closed` at Watch and report that holds that stage's account. Its
name is the name of the stop it ends, so it never shares a key with a first close, or with a second
close of another stop."""

from typing import Any

import pytest

from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.conftest import START

ACCOUNT = "Watch and report left no round branch"


def closed(stage=Stage.WATCH_AND_REPORT, account: str | None = ACCOUNT, ends_stop: Any = 1):
    return Closed(
        work="work-1",
        stage=stage,
        round=1,
        by=WHO_CLOSED,
        at=START,
        account=account,
        ends_stop=ends_stop,
    )


def test_a_first_and_a_second_close_at_one_place_have_different_keys():
    first, second, later = closed(ends_stop=None), closed(), closed(ends_stop=2)
    assert (first.name, second.name, later.name) == ("", "second", "second 2")
    assert len({first.key, second.key, later.key}) == 3
    assert (first.second, second.second, later.second) == (False, True, True)


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY, Stage.RELEASE])
def test_a_second_close_is_only_at_watch_and_report(stage):
    with pytest.raises(ValueError, match="Watch and report"):
        closed(stage=stage)


def test_a_second_close_holds_its_account():
    with pytest.raises(ValueError, match="account"):
        closed(account=None)


@pytest.mark.parametrize("ends_stop", [0, -1, True, "2", 2.0])
def test_the_stop_a_second_close_ends_is_a_stops_number(ends_stop):
    with pytest.raises(ValueError, match="stop"):
        closed(ends_stop=ends_stop)
