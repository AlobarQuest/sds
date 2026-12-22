"""One piece of work, stopped at a time limit: its answer or its own error in time, and past the
limit a `TimeoutError`, with what it held stopped."""

import threading

import pytest

from sds.identity_and_secrets.time_limit import TimeLimit


def test_work_that_ends_in_time_gives_its_answer_and_nothing_is_stopped():
    stopped = []
    limit = TimeLimit(30.0)

    def work():
        limit.stops(lambda: stopped.append("held"))
        return "the answer"

    assert limit.run(work) == "the answer"
    assert stopped == []


def test_works_own_error_is_raised_as_it_is():
    def work():
        raise LookupError("its own")

    with pytest.raises(LookupError, match="its own"):
        TimeLimit(30.0).run(work)


def test_past_the_limit_what_the_work_holds_is_stopped_and_the_caller_goes_on():
    ending = threading.Event()
    limit = TimeLimit(0.05)

    def work():
        limit.stops(ending.set)
        ending.wait(30.0)

    with pytest.raises(TimeoutError):
        limit.run(work)
    assert ending.is_set()


def test_what_the_work_takes_hold_of_after_the_limit_is_stopped_at_once():
    past, stopped = threading.Event(), threading.Event()
    limit = TimeLimit(0.05)

    def work():
        past.wait(30.0)
        limit.stops(stopped.set)

    with pytest.raises(TimeoutError):
        limit.run(work)
    past.set()
    assert stopped.wait(30.0)
