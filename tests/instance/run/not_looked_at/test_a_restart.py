"""What house rule 4's lane told of a member's app, or of a work it couldn't read, stays open until
a run reads that again."""

import pytest

from sds.instance.alert_keys import not_stored_key, restart_key
from sds.intake.answers import Taken
from sds.members_and_directives.footprint import DoesntDeploy
from sds.record.errors import UnreadableEntryError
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


class Unread:
    """Makes the member's standing work one that can't be read, and, with `anyones`, one that can't
    be said to be the member's. While `answers` is False, the record's list of works raises."""

    def __init__(self, flow, monkeypatch):
        self.is_unread = True
        self.anyones = False
        self.answers = True
        flow.stands()
        record = flow.record
        entries, opening, works = record.entries, record.opening, record.works

        def reads_entries(work):
            if work == STANDING and self.is_unread:
                raise UnreadableEntryError("made up")
            return entries(work)

        def reads_opening(work):
            if work == STANDING and self.is_unread and self.anyones:
                raise UnreadableEntryError("made up")
            return opening(work)

        def reads_works():
            if not self.answers:
                raise ConnectionError("made up")
            return works()

        monkeypatch.setattr(record, "entries", reads_entries)
        monkeypatch.setattr(record, "opening", reads_opening)
        monkeypatch.setattr(record, "works", reads_works)


@pytest.fixture
def unread(flow, monkeypatch):
    return Unread(flow, monkeypatch)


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
