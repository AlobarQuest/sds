"""The read route's place says whether the client may accept the round the work stands in, and when
they can't, why: the `CantAccept` member's name, or `CouldntRead` by its class name alone (D-132).

Each case is set up by `tests/release/acceptance/conftest.py`'s `CASES`, so the read and the path
judge the same ones, after the client's request, which names the member the read shows.
`NOT_THIS_ROUND` is left out: the read names no round, so the round is always the one the work
stands in.
"""

import pytest

from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.kind_of_work import RebuiltChange
from tests.decide.conftest import requested
from tests.instance.web.client_paths.reading.conftest import place_of
from tests.orchestrator.same_change.conftest import scripted_rebuild
from tests.release.acceptance.conftest import CASES, COULDNT_READ, waits

FROM_THE_READ = [one for one in CantAccept if one is not CantAccept.NOT_THIS_ROUND]


def set_up(make_flow, setup):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    setup(flow)


def test_work_at_the_gate_may_be_accepted_with_no_refusal(read_one, make_flow):
    set_up(make_flow, waits)
    place = place_of(read_one, "work-a")
    assert (place["may_accept"], place["refusal"]) == (True, None)


@pytest.mark.parametrize("refusal", FROM_THE_READ, ids=lambda one: one.name)
def test_work_the_client_cant_accept_names_its_refusal(read_one, make_flow, refusal):
    set_up(make_flow, CASES[refusal][0])
    place = place_of(read_one, "work-a")
    assert (place["may_accept"], place["refusal"]) == (False, refusal.name)


@pytest.mark.parametrize(
    "said", [RebuiltChange.DIFFERENT, RebuiltChange.COULDNT_BE_COMPARED], ids=lambda one: one.name
)
def test_a_rebuilt_round_whose_change_isnt_found_the_same_may_be_accepted(
    read_one, make_flow, said
):
    set_up(make_flow, lambda flow: scripted_rebuild(flow, said))
    place = place_of(read_one, "work-a")
    assert (place["may_accept"], place["refusal"]) == (True, None)


def test_a_fact_that_couldnt_be_read_is_named_by_its_class_alone(read_one, make_flow):
    set_up(make_flow, CASES[COULDNT_READ][0])
    place = place_of(read_one, "work-a")
    assert (place["may_accept"], place["refusal"]) == (False, CouldntRead.__name__)


def test_a_work_not_in_the_flow_has_no_place_still(read_one, make_flow):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    assert place_of(read_one, "work-a") is None
