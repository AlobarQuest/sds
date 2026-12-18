"""The work as SDS names it outside the record: its id and its first entry's time, in UTC."""

from datetime import UTC, datetime, timedelta, timezone

from sds.orchestrator.work_name import work_name

STARTED = datetime(2026, 12, 18, 20, 47, 0, 123456, tzinfo=UTC)


def test_it_is_the_id_and_the_first_entrys_time_in_utc():
    assert work_name("work-1", STARTED) == "work-1@2026-12-18T20:47:00.123456+00:00"


def test_the_same_moment_in_another_zone_gives_the_same_name():
    elsewhere = STARTED.astimezone(timezone(timedelta(hours=-5)))
    assert work_name("work-1", elsewhere) == work_name("work-1", STARTED)


def test_the_same_id_started_at_another_time_gives_another_name():
    assert work_name("work-1", STARTED + timedelta(microseconds=1)) != work_name("work-1", STARTED)
