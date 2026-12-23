"""What counts as a deploy, a rollback, or a restart of a member's app under way: asked for, not
settled, and within the time limit of the stage that asked, counted from the ask."""

from datetime import timedelta

import pytest

from sds.members_and_directives.kinds_of_change import BACKUP
from sds.orchestrator.entries import Closed, Outcome, Retried, StageLine
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import Stage
from sds.orchestrator.under_way import is_acting
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY, RUNNING
from sds.watch_and_report.read_again import READ
from tests.members_and_directives.restart.conftest import STANDING, RestartFlow

RELEASE, WATCH = Stage.RELEASE, Stage.WATCH_AND_REPORT


@pytest.fixture
def flow():
    return RestartFlow()


def acting(flow):
    return is_acting(STANDING, flow.record.entries(STANDING), flow.limits, flow.now)


def at(flow, stage, by):
    return {"work": STANDING, "stage": stage, "round": 1, "by": by, "at": flow.now}


@pytest.mark.parametrize(
    ("stage", "name"), [(RELEASE, "the write"), (WATCH, RUNNING), (WATCH, ROLLBACK_DEPLOY)]
)
def test_its_acting_from_its_ask_to_the_stages_limit(flow, stage, name):
    flow.stands(stage=stage)
    assert not acting(flow)
    flow.later(minutes=50)
    flow.record.add(flow.asks(name, stage))

    flow.now += flow.limits.of(stage)
    assert acting(flow)
    flow.later(seconds=1)
    assert not acting(flow)


def test_a_read_at_watch_and_report_is_no_rollback(flow):
    flow.stands(flow.asks(READ, WATCH), stage=WATCH)
    assert not acting(flow)


def test_a_backup_never_acts_on_the_app(flow):
    flow.stands(flow.asks(), kind=BACKUP.name)
    assert not acting(flow)


def test_a_release_with_its_line_is_settled(flow):
    line = StageLine(**at(flow, RELEASE, flow.instance), outcome=Outcome.DONE, line="released")
    flow.stands(flow.asks(), line)
    assert not acting(flow)


def test_held_work_is_settled(flow):
    flow.stands(flow.asks(RUNNING, WATCH), flow.is_held(), stage=WATCH)
    assert not acting(flow)


def test_the_wardens_retry_of_stuck_work_acts_only_once_it_asks_again(flow):
    flow.stands(flow.asks(), flow.answers(), flow.is_stuck())
    assert not acting(flow)
    flow.record.add(Retried(**at(flow, RELEASE, flow.warden), call_name="the write"))
    assert not acting(flow)
    flow.record.add(flow.asks("the write, after the Warden's retry 1"))
    assert acting(flow)


@pytest.mark.parametrize("answered", [False, True])
def test_closed_work_acts_only_while_its_ask_has_no_reply(flow, answered):
    flow.stands(flow.asks(), *([flow.answers()] if answered else []))
    flow.record.add(Closed(**at(flow, RELEASE, flow.warden), account="closed"))
    assert acting(flow) is not answered


def test_the_bound_is_the_limit_of_the_stage_that_asked(flow):
    limits = {stage: timedelta(hours=1) for stage in Stage}
    flow.limits = TimeLimits(limits | {WATCH: timedelta(hours=3)})
    flow.stands(flow.asks(RUNNING, WATCH), stage=WATCH)
    flow.later(hours=2)
    assert acting(flow)
