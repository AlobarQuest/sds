"""`Place.closed_by_the_warden` says whether the Warden closed the work, by a first close or a
second close (D-153): the one home of that fact for every reader."""

from tests.orchestrator.second_close.conftest import Ending


def test_work_cancelled_and_stopped_with_no_close_isnt_closed_by_the_warden():
    ending = Ending("cancelled")
    ending.stop()
    place = ending.place()
    assert (place.closed, place.closed_again) == (None, None)
    assert place.closed_by_the_warden is False


def test_work_with_a_first_close_only_is_closed_by_the_warden():
    ending = Ending("closed")
    ending.stop()
    place = ending.place()
    assert place.closed is not None
    assert place.closed_again is None
    assert place.closed_by_the_warden is True


def test_work_with_a_second_close_only_is_closed_by_the_warden():
    ending = Ending("cancelled")
    ending.stop()
    ending.close()
    place = ending.place()
    assert place.closed is None
    assert place.closed_again is not None
    assert place.closed_by_the_warden is True
