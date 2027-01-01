"""A run that ended while the application that took over served alone, and didn't answer: the next
run has the other one serve again, both ways."""

import pytest

from sds.checks.result import Answer
from tests.landlord.move_build.conftest import OLD, SITES, Killed

NEW = "newapp1"


def _killed():
    raise Killed


def _ends_alone(moving, way, why):
    """Ends a run, by `why`, once the other application is stopped and `to` has stopped answering;
    the command that began it, `to`, and the other one."""
    act, to, by = moving.move, NEW, OLD
    if way == "back":
        act, to, by = moving.moved().put_back, OLD, NEW
    goes_on = moving.coolify.goes_on

    def breaks():
        stops = by in moving.coolify.stopping
        goes_on()
        if stops:
            moving.coolify.goes_on = goes_on
            moving.broken.add(to)
            if why == "the Warden's stop":
                moving.says("stop\n")
            elif why == "a kill":
                moving.then = [_killed]
            else:
                moving.coolify.failing.add(("POST", "deploy"))

    moving.coolify.goes_on = breaks
    try:
        assert act().answer is not Answer.PASSED
    except Killed:
        assert why == "a kill"
    assert moving.serving() == [to]
    assert moving.created()["uuid"] == to
    moving.says("clear\n")
    moving.coolify.failing.clear()
    return act, to, by


@pytest.mark.parametrize("why", ["the Warden's stop", "a kill", "the hosting"])
@pytest.mark.parametrize("way", ["there", "back"])
def test_the_next_run_starts_the_other_one_again(moving, way, why):
    act, to, by = _ends_alone(moving, way, why)
    began = moving.running.launches.now()
    result = act()
    assert result.answer is Answer.FAILED
    assert "started again" in result.reason
    # The app is down until then, so it isn't left so for as long as a start may take.
    assert (moving.running.launches.now() - began).total_seconds() < 120
    for site in SITES:
        assert set(moving.serving(site)) == {to, by}
    moving.broken.clear()
    assert act().answer is Answer.PASSED
    assert moving.serving() == [to]


@pytest.mark.parametrize("way", ["there", "back"])
def test_the_next_run_starts_the_other_one_when_the_first_doesnt_come_up(moving, way):
    act, to, by = _ends_alone(moving, way, "a kill")
    moving.docker.hosted.pop(moving.coolify.newest(to))
    moving.coolify.unhealthy.add(to)
    result = act()
    assert result.answer is Answer.FAILED
    assert "started again" in result.reason
    assert moving.serving() == [by]


def test_the_next_run_holds_to_the_wardens_stop(moving):
    act, to, _ = _ends_alone(moving, "there", "a kill")
    moving.says("stop\n")
    result = act()
    assert result.answer is Answer.FAILED
    assert "the Warden's stop" in result.reason
    assert moving.serving() == [to]


@pytest.mark.parametrize("way", ["there", "back"])
def test_the_other_one_gets_its_domains_back_when_they_were_taken(moving, way):
    act, to, by = moving.move, NEW, OLD
    if way == "back":
        act, to, by = moving.moved().put_back, OLD, NEW
    does = moving.hand.does

    def killed_once_taken(*what):
        does(*what)
        if what == ("domains", by, 0):
            moving.hand.does = does
            raise Killed

    moving.hand.does = killed_once_taken
    with pytest.raises(Killed):
        act()
    moving.broken.add(to)
    result = act()
    assert result.answer is Answer.FAILED
    assert "started again" in result.reason
    for site in SITES:
        assert set(moving.serving(site)) == {to, by}
