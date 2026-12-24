"""A page gives every work that waits for a person, whatever page its age puts it on, and only
those.

PostgreSQL gives the names that may wait, from the kinds of entry each work holds, and the reader
judges each one. `EVERY_STATE` checks that no work that waits is left out by the first: each flow
here is cut after each of its entries, so each state it went through is a work of its own, and the
page PostgreSQL gives is held to the one read from every work the record holds.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.entries import Cancelled, Outcome, StageLine, Stopped
from sds.orchestrator.exposures import Exposed, MarkedRotated, exposure_work
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import first_entry
from sds.orchestrator.stages import LAST, Stage
from sds.orchestrator.waiting import LimitsAt
from sds.record.work_pages import WORKS_ON_A_PAGE, WaitsFor
from tests.decide.conftest import requested
from tests.orchestrator.close.conftest import came_to_the_warden, closed
from tests.orchestrator.conftest import START, Flow, InMemoryRecord
from tests.orchestrator.lift.conftest import held_work
from tests.orchestrator.second_close.conftest import ENDINGS, Ending
from tests.orchestrator.stuck.conftest import add_refusal, retried_entry, stuck_entry
from tests.record.pages.conftest import finished_works, put_in, renamed
from tests.record.reading.conftest import EVERYONE, a_page, asked_for
from tests.release.acceptance.conftest import CASES, UNJUDGED, seed, waits
from tests.release.conftest import reading_flow

LIMIT = timedelta(days=1)
LIMITS = TimeLimits(dict.fromkeys(Stage, LIMIT))
CLIENT = frozenset({WaitsFor.THE_CLIENT})
WARDEN = frozenset({WaitsFor.THE_WARDEN})
OLD = timedelta(days=400)


def set_up(setup):
    """A flow for asked-for work, taken where `setup` takes it."""
    flow = reading_flow()
    flow.record.add(requested(flow))
    setup(flow)
    return flow


def stuck_then_retried(flow):
    flow.run_to(Stage.RELEASE)
    add_refusal(flow)
    flow.record.add(stuck_entry(flow))
    flow.record.add(retried_entry(flow))
    flow.run_accepted()


def came_then_closed(flow):
    came_to_the_warden(flow)
    flow.record.add(closed(flow))


def closed_at_decide(flow):
    flow.run_to(Stage.DECIDE)
    flow.record.add(closed(flow, stage=Stage.DECIDE))


def stopped_then(add):
    """Work at Decide that SDS stopped, with what `add` gives added after."""

    def setup(flow):
        flow.run_to(Stage.DECIDE)
        flow.record.add(stop_here(flow, Stage.DECIDE))
        flow.record.add(add(flow))

    return setup


def failed_last_then_stopped():
    """Work whose last stage's line says it failed, stopped there."""
    flow = finished_flow()
    line = flow.record.kept.pop()
    assert isinstance(line, StageLine) and line.stage is LAST
    flow.record.kept.append(replace(line, outcome=Outcome.FAILED))
    flow.record.kept.append(stop_here(flow, LAST))
    return flow


def stop_here(flow, stage):
    return Stopped(
        work=flow.work, stage=stage, round=1, by=flow.instance, at=flow.now, reason="made up"
    )


def cancel_at_decide(flow):
    return Cancelled(work=flow.work, stage=Stage.DECIDE, round=1, by=flow.client, at=flow.now)


def an_ending(how):
    ending = Ending(how)
    ending.stop()
    ending.close()
    return ending.flow


FLOWS = {
    "at Decide, then finished": lambda: finished_flow(),
    "stuck, then retried": lambda: set_up(stuck_then_retried),
    "came to the Warden, then closed": lambda: set_up(came_then_closed),
    "stopped, then cancelled": lambda: set_up(stopped_then(cancel_at_decide)),
    "stopped, then closed": lambda: set_up(
        stopped_then(lambda flow: closed(flow, stage=Stage.DECIDE))
    ),
    "closed at Decide": lambda: set_up(closed_at_decide),
    "failed at the last stage, then stopped": lambda: failed_last_then_stopped(),
    "held": lambda: held_work().flow,
    **{f"{how}, stopped, closed": lambda how=how: an_ending(how) for how in ENDINGS},
    **{f"acceptance: {case}": lambda case=case: set_up(CASES[case][0]) for case in CASES},
    **{
        f"unjudged: {case}": lambda case=case: set_up(lambda flow: seed(flow, UNJUDGED[case]))
        for case in UNJUDGED
    },
}


def finished_flow():
    flow = reading_flow()
    flow.record = InMemoryRecord()
    asked_for(flow)
    flow.run_accepted()
    return flow


def every_state():
    """Each flow's entries, cut after each one, each cut under a name of its own."""
    for number, make in enumerate(FLOWS.values()):
        flow = make()
        entries = list(flow.record.entries(flow.work))
        if first_entry(flow.work, tuple(entries)) is None:
            entries.insert(0, requested(flow))
        for cut in range(1, len(entries) + 1):
            yield renamed(entries[:cut], f"flow-{number:02}-{cut:02}")


def names(works):
    return [work.work for work in works]


@pytest.mark.parametrize("people", [CLIENT, WARDEN, EVERYONE], ids=["client", "Warden", "both"])
def test_every_state_that_waits_is_given_and_no_other(pages, fresh, people):
    memory = InMemoryRecord()
    for entries in every_state():
        memory.kept.extend(entries)
    put_in(fresh, memory.kept)

    read = a_page(pages, 1, people)
    every = a_page(memory, 1, people)

    assert read.waiting == every.waiting
    assert (read.works, read.pages) == (every.works, every.pages)
    assert {work.waits_for for work in read.waiting} == people
    # The database left most of the rest out, so a page doesn't read them.
    may_wait = pages.page(1, people).may_wait
    assert set(names(every.waiting)) <= set(may_wait)
    assert len(may_wait) < every.pages * WORKS_ON_A_PAGE / 2


def test_every_state_past_its_limit_is_given_for_the_warden_and_no_other(pages, fresh):
    memory = InMemoryRecord()
    for entries in every_state():
        memory.kept.extend(entries)
    put_in(fresh, memory.kept)
    late = LimitsAt(LIMITS, START + OLD)

    read = a_page(pages, 1, EVERYONE, limits=late)
    every = a_page(memory, 1, EVERYONE, limits=late)

    assert read.waiting == every.waiting
    in_time = a_page(pages, 1, EVERYONE, limits=LimitsAt(LIMITS, START)).waiting
    assert len(read.waiting) > len(in_time)


@pytest.mark.parametrize("stage", [Stage.DECIDE, Stage.VERIFY])
def test_an_old_work_past_its_limit_waits_for_the_warden_and_still_for_the_client(
    pages, fresh, make_flow, stage
):
    flow = make_flow("old-late", START - OLD)
    if stage is Stage.DECIDE:
        asked_for(flow)
    else:
        flow.record.add(requested(flow))
        waits(flow)
    asked_for(make_flow("in-time", START))
    finished_works(fresh, WORKS_ON_A_PAGE)
    limits = LimitsAt(LIMITS, START + LIMIT / 2)

    for number in (1, 2):
        [late] = a_page(pages, number, WARDEN, limits=limits).waiting
        assert (late.work, late.waits_for) == ("old-late", WaitsFor.THE_WARDEN)
    assert names(a_page(pages, 1, CLIENT).waiting) == ["in-time", "old-late"]


def test_an_old_work_that_waits_for_the_client_is_found_from_every_page(pages, fresh, make_flow):
    asked_for(make_flow("old-approval", START - OLD))
    acceptance = make_flow("old-acceptance", START - OLD - timedelta(days=1))
    acceptance.record.add(requested(acceptance))
    waits(acceptance)
    finished_works(fresh, WORKS_ON_A_PAGE * 2)

    for number in (1, 2, 3):
        page = a_page(pages, number, CLIENT)
        assert names(page.waiting) == ["old-approval", "old-acceptance"]
        assert {work.waits_for for work in page.waiting} == CLIENT
        assert page.pages == 3
    assert names(page.works) == ["old-approval", "old-acceptance"]


def test_an_old_work_that_waits_for_the_warden_is_theirs_to_see_and_not_the_clients(
    pages, fresh, make_flow
):
    flow = make_flow("old-came", START - OLD)
    flow.record.add(requested(flow))
    came_to_the_warden(flow)
    finished_works(fresh, WORKS_ON_A_PAGE)

    [work] = a_page(pages, 1).waiting
    assert (work.work, work.waits_for) == ("old-came", WaitsFor.THE_WARDEN)
    assert a_page(pages, 1, CLIENT).waiting == ()


def test_an_old_exposed_credential_is_given_on_every_page_until_its_marked(pages, fresh, record):
    flow = Flow()
    work = exposure_work("client-1", "found in a made-up log")
    at = {"work": work, "stage": Stage.INTAKE, "round": 1, "at": START - OLD}
    record.add(
        Exposed(**at, by=flow.module_actor, client="client-1", secret="model_secret", fact="a log")
    )
    finished_works(fresh, WORKS_ON_A_PAGE)

    def given(number):
        return names(a_page(pages, number, CLIENT).exposures)

    assert (given(1), given(2)) == ([work], [work])
    record.add(MarkedRotated(**at, by=flow.client))
    assert (given(1), given(2)) == ([], [work])
