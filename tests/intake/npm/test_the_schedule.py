"""How often the npm reporter reads a member: once every `every`, whatever the runner's passes, and
across a restart, since the member's record says when it was last read."""

from datetime import timedelta

import pytest

from sds.intake.answers import Taken
from sds.intake.npm_updates import READ_AT, REPORTER, NpmReporter
from sds.members_and_directives.people import Member, Portfolio
from sds.orchestrator.stop import Switch
from sds.record.member_entries import MemberName
from tests.intake.npm.conftest import CLIENT, EVERY, MEMBER, NAMED, NOW

PASS = timedelta(seconds=30)
SECOND = Member(name="member-b", client=CLIENT)


@pytest.fixture
def read(dependencies):
    """The members whose repository was read, in order."""
    members, installed = [], dependencies.installed
    dependencies.installed = lambda member: members.append(member) or installed(member)
    return members


def restarted(reporter):
    """A reporter of an instance that started again on the same record."""
    parts = ("dependencies", "registry", "record", "works", "members", "stop", "every")
    return NpmReporter(**{part: getattr(reporter, part) for part in parts})


def test_the_passes_between_two_reads_ask_nothing_and_add_nothing(
    reporter, registry, read, member_record
):
    for number in range(EVERY // PASS):
        assert reporter.report(NOW + number * PASS) == ()
    assert (read, registry.asked) == ([NAMED], ["left-pad"])
    [fact] = member_record.entries(NAMED)
    assert (fact.kind, fact.by, fact.at) == (None, REPORTER, NOW)
    assert fact.fact.startswith(READ_AT)


def test_once_the_time_has_passed_the_member_is_read_again(reporter, registry, read, works):
    reporter.report(NOW)
    registry.versions["left-pad"] = "1.4.0"
    assert reporter.report(NOW + EVERY - PASS) == ()
    [answer] = reporter.report(NOW + EVERY)
    assert read == [NAMED, NAMED]
    assert works.entries(answer.answer.work)


def test_a_restart_reads_only_once_the_time_has_passed(reporter, read):
    reporter.report(NOW)
    for number in range(1, 20):
        reporter = restarted(reporter)
        reporter.report(NOW + number * PASS)
    assert read == [NAMED]
    restarted(reporter).report(NOW + EVERY)
    assert read == [NAMED, NAMED]


def test_a_read_that_failed_is_made_again_at_the_next_time(reporter, dependencies, read):
    dependencies.raises = OSError("zz")
    [failed] = reporter.report(NOW)
    assert failed.answer.taken is Taken.COULDNT_CHECK
    assert reporter.report(NOW + PASS) == ()
    assert len(reporter.report(NOW + EVERY)) == 1
    assert read == [NAMED, NAMED]


def test_each_member_has_its_own_time(reporter, dependencies, read):
    second = MemberName.of(SECOND)
    reporter.report(NOW)
    dependencies.members.append(second)
    reporter.members = lambda: Portfolio(CLIENT, [MEMBER, SECOND])
    reporter.report(NOW + PASS)
    assert read == [NAMED, second]
    reporter.report(NOW + EVERY)
    assert read == [NAMED, second, NAMED]


def test_under_the_stop_nothing_is_read_and_the_time_isnt_used_up(reporter, read, member_record):
    class Settable:
        switch = Switch.STOPPED

        def ask(self, stage):
            return self.switch

    reporter.stop = Settable()
    assert reporter.report(NOW) == ()
    assert member_record.entries(NAMED) == ()
    reporter.stop.switch = Switch.CLEAR
    reporter.report(NOW + PASS)
    assert read == [NAMED]


def test_a_read_the_record_cant_keep_isnt_made(reporter, read, member_record):
    def refuses(entry):
        raise OSError("zz-database-said")

    member_record.add = refuses
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert "zz-database-said" not in answer.answer.reason
    assert read == []


def test_a_time_after_now_holds_no_read_back(reporter, read):
    reporter.report(NOW + timedelta(days=30))
    reporter.report(NOW)
    assert read == [NAMED, NAMED]


def test_it_says_whom_it_looked_at_whole_so_a_condition_thats_gone_closes(reporter, dependencies):
    dependencies.raises = OSError("zz")
    reporter.report(NOW)
    assert reporter.looked == {None}

    dependencies.raises = None
    reporter.report(NOW + EVERY)
    assert reporter.looked == {None, NAMED}

    reporter.report(NOW + EVERY + PASS)
    assert reporter.looked == {None}


@pytest.mark.parametrize("held", range(2, 5))
def test_a_run_the_stop_cut_short_didnt_look_at_the_member_whole(reporter, held):
    """The stop is set at one of the run's asks, and clear again at the next."""
    asks = []

    class Blinks:
        def ask(self, stage):
            asks.append(stage)
            return Switch.STOPPED if len(asks) == held else Switch.CLEAR

    reporter.stop = Blinks()
    reporter.report(NOW)
    assert len(asks) >= held
    assert reporter.looked == {None}
