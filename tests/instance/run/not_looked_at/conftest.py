"""One lane over its own made-up member, run by the real runner, whose alerts go through its book to
a made-up alert-hub."""

from dataclasses import replace

import pytest

from sds.instance.reporting import SaysWhereItLooked
from sds.record.errors import UnreadableEntryError
from tests.instance.run.alerts.conftest import passes
from tests.instance.run.conftest import named

__all__ = ["passes"]


class Looked:
    """`look` is one run of the flow's lane, `later` after the last, and the runner's pass around
    it. `statuses` are those sent on a key."""

    def __init__(self, wired, passes, clock, hub, flow):
        self.instance = wired.instance
        self._flow, self._clock, self._hub = flow, clock, hub
        self._loop = passes(replace(wired, reporters=named(SaysWhereItLooked(flow.lane))))

    def look(self, **later):
        self._flow.later(**later)
        self._clock.now = self._flow.now
        self._loop.run()

    def statuses(self, key):
        return [each["status"] for each in self._hub.sent if each["key"] == key]


class Unread:
    """Makes `work` one that can't be read while `is_unread`, and, with `anyones`, one that can't be
    said to be any member's. While `answers` is False, the record's list of works raises."""

    def __init__(self, record, work, monkeypatch):
        self.is_unread = False
        self.anyones = False
        self.answers = True
        entries, opening, works = record.entries, record.opening, record.works

        def reads_entries(asked):
            if asked == work and self.is_unread:
                raise UnreadableEntryError("made up")
            return entries(asked)

        def reads_opening(asked):
            if asked == work and self.is_unread and self.anyones:
                raise UnreadableEntryError("made up")
            return opening(asked)

        def reads_works():
            if not self.answers:
                raise ConnectionError("made up")
            return works()

        monkeypatch.setattr(record, "entries", reads_entries)
        monkeypatch.setattr(record, "opening", reads_opening)
        monkeypatch.setattr(record, "works", reads_works)


@pytest.fixture
def looked(wired, passes, clock, hub):
    return lambda flow: Looked(wired, passes, clock, hub, flow)
