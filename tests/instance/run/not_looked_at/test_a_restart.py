"""What house rule 4's lane told of a member's app, or of a work it couldn't read, stays open until
a run reads that again."""

import pytest

from sds.instance.alert_keys import not_stored_key, restart_key
from sds.intake.answers import Taken
from sds.members_and_directives.footprint import DoesntDeploy
from tests.instance.run.not_looked_at.conftest import Unread
from tests.members_and_directives.restart.conftest import MEMBER, NAME, STANDING, RestartFlow

FIRING, RESOLVED = "firing", "resolved"


@pytest.fixture
def flow():
    return RestartFlow()


class NothingDeployed:
    def release_part(self, member):
        return MEMBER, DoesntDeploy(MEMBER)


def test_restarts_past_their_limit_stay_open_while_the_app_isnt_read(flow, looked):
    flow.lane.attempts = 1
    runs = looked(flow)
    key = restart_key(runs.instance, NAME)
    runs.look()
    [flow.work] = flow.works()
    flow.run()
    flow.app.up = False
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING]

    deployed, flow.lane.parts = flow.lane.parts, NothingDeployed()
    flow.app.up = True
    runs.look(minutes=5)
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING]

    flow.lane.parts = deployed
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING, RESOLVED]


@pytest.fixture
def unread(flow, monkeypatch):
    """The member's standing work, which can't be read."""
    flow.stands()
    work = Unread(flow.record, STANDING, monkeypatch)
    work.is_unread = True
    return work


@pytest.mark.parametrize("anyones", [False, True], ids=["the member's", "anyone's"])
def test_a_work_that_cant_be_read_stays_told_once_the_app_is_back(flow, looked, unread, anyones):
    unread.anyones = anyones
    runs = looked(flow)
    about = None if anyones else NAME
    key = not_stored_key(restart_key(runs.instance, about), Taken.COULDNT_CHECK)
    runs.look()
    assert runs.statuses(key) == [FIRING]

    flow.app.up = True
    runs.look(minutes=5)
    unread.answers = False
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING]

    unread.answers, unread.is_unread = True, False
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING, RESOLVED]


def test_a_record_that_cant_be_read_stays_told_once_the_app_is_back(flow, looked, unread):
    unread.is_unread = unread.answers = False
    runs = looked(flow)
    key = not_stored_key(restart_key(runs.instance, NAME), Taken.COULDNT_CHECK)
    runs.look()
    runs.look(hours=1, minutes=5)
    assert runs.statuses(key) == [FIRING]

    flow.app.up = True
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING]

    unread.answers = True
    runs.look(minutes=5)
    assert runs.statuses(key) == [FIRING, RESOLVED]
