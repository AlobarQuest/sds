"""A pass stays fast as the history grows: over a record of 5,000 finished works and a few open
ones, the first pass after a start reads each work once, and each later pass reads none that hasn't
changed. Both the time and the entries PostgreSQL reads have a limit. The time has room for a slow
runner."""

import time

from sds.instance.alarm import AT_ITS_END
from sds.instance.outside import GISTS
from tests.record.pages.conftest import finished, finished_works

MANY = 5_000
OPEN = ("open-a", "open-b", "open-c")
MOST_SECONDS_AT_THE_START = 30.0
MOST_SECONDS = 3.0
# To see which works changed, each list of them reads the last entry of each, or a few entries by
# another plan of PostgreSQL's. PostgreSQL 18 reads 1.
MOST_FOR_A_LIST = 3
# The works are listed for the runner itself, and for each lane that's due.
MOST_LISTS_AT_THE_START, MOST_LISTS = 10, 4


def test_a_pass_stays_fast_over_5000_finished_works(
    runner, record, fresh, waits_at_decide, reads, entries_read, clock
):
    each = finished_works(fresh, MANY)
    for work in OPEN:
        waits_at_decide(work)
    # A list reads far less than the works hold.
    assert each > MOST_FOR_A_LIST * MOST_LISTS

    def a_pass():
        reads.clear()
        before, began = entries_read(), time.monotonic()
        runner.one_pass()
        return time.monotonic() - began, entries_read() - before

    # The few open works are read again as the pass steps them, so they have some room.
    room = 5_000
    took, read = a_pass()
    assert took < MOST_SECONDS_AT_THE_START
    assert [reads.count(finished(number)) for number in (0, 42, MANY - 1)] == [1, 1, 1]
    assert len([work for work in reads if work.startswith("finished-")]) == MANY
    assert read < MANY * (each + MOST_LISTS_AT_THE_START * MOST_FOR_A_LIST) + room

    for _ in range(2):
        clock.later(60)
        took, read = a_pass()
        assert took < MOST_SECONDS
        assert reads == []
        assert read < MANY * MOST_LISTS * MOST_FOR_A_LIST + room

    # Each scan a lane, a station, or a step makes of every work is one list, whichever is due.
    for gist in GISTS:
        before, began = entries_read(), time.monotonic()
        assert len(record.gists(gist)) >= MANY + len(OPEN)
        assert time.monotonic() - began < MOST_SECONDS
        assert entries_read() - before < MANY * MOST_FOR_A_LIST + room
    assert reads == []
    assert [record.gists(AT_ITS_END)[work] for work in OPEN] == [None] * len(OPEN)
