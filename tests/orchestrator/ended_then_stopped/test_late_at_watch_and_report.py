"""The Warden's second close of closed or cancelled work that no stop shows on, at Watch and report:
it takes the number the next stop there would have, and ends the work there. It's read, and the act
doesn't add it yet (`test_rule_29.py`)."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import close_at, ended_at
from tests.orchestrator.ended_then_stopped.conftest import place_of, retry, second_close, stop
from tests.orchestrator.watch_and_report.conftest import Watching

each_way = pytest.mark.parametrize("how", ["closed", "cancelled"])


def at_watch_and_report(how):
    watching = ended_at(Stage.VERIFY, how)
    watching.run_to(Stage.WATCH_AND_REPORT)
    return watching


@each_way
def test_a_second_close_with_no_stop_ends_the_work(how):
    watching = at_watch_and_report(how)
    flow = watching.flow
    late = flow.now + flow.limits.of(Stage.WATCH_AND_REPORT) * 10
    assert flow.limits.past(place_of(flow), late) is not None

    entry = second_close(flow)

    place = place_of(flow)
    assert (place.closed_again, place.at_its_end) == (entry, True)
    assert flow.limits.past(place, late) is None
    assert flow.step().kind is StepKind.CLOSED
    assert (watching.lines(), watching.github.placed) == ([], [])


@each_way
def test_a_late_second_close_of_a_stop_a_retry_lifted_has_no_effect(how):
    watching = at_watch_and_report(how)
    flow = watching.flow
    stop(flow)
    retry(flow)
    second_close(flow)
    assert place_of(flow).closed_again is None
    assert not place_of(flow).ends_at_once

    entry = second_close(flow, number=2)

    assert place_of(flow).closed_again == entry


@each_way
def test_a_stop_that_came_in_first_with_its_number_is_the_one_it_ends(how):
    flow = at_watch_and_report(how).flow
    stop(flow)
    entry = second_close(flow)
    place = place_of(flow)
    assert (place.closed_again, place.stopped) == (entry, None)


@each_way
def test_a_stop_after_it_doesnt_show(how):
    flow = at_watch_and_report(how).flow
    entry = second_close(flow)
    stop(flow)
    place = place_of(flow)
    assert (place.closed_again, place.stopped) == (entry, None)


@each_way
@pytest.mark.parametrize("number", [2, 3])
def test_one_with_any_other_number_has_no_effect(how, number):
    watching = at_watch_and_report(how)
    second_close(watching.flow, number=number)
    assert place_of(watching.flow).closed_again is None
    assert watching.run().kind is StepKind.FINISHED


@each_way
def test_one_after_the_work_finished_has_no_effect(how):
    watching = at_watch_and_report(how)
    assert watching.run().kind is StepKind.FINISHED
    second_close(watching.flow)
    assert place_of(watching.flow).closed_again is None
    assert watching.flow.step().kind is StepKind.FINISHED


def test_one_on_work_that_hadnt_ended_has_no_effect():
    flow = Watching().run_to(Stage.WATCH_AND_REPORT)
    second_close(flow)
    assert place_of(flow).closed_again is None


def test_one_after_a_first_close_at_watch_and_report_ends_the_work():
    flow = Watching().run_to(Stage.WATCH_AND_REPORT)
    close_at(flow, Stage.WATCH_AND_REPORT)
    entry = second_close(flow)
    assert place_of(flow).closed_again == entry
