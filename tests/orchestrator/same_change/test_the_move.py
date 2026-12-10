"""What follows Verify's line in a rebuilt round of work someone asked for, read from the line's
rebuilt-change fact (D-136, D-139). The same change goes to Release, accepted as the same change; a
different change, or one that couldn't be compared, waits for the client, as any round does."""

import pytest

from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import REBUILT_CHANGE, Approval, Door, RebuiltChange
from sds.orchestrator.next_move import MoveTo, UnstatedCaseError, Wait, next_move
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import line, place_at

WAITS = Wait("Release waits for the client's acceptance")


def verified(flow, said, round=2, rebuilt_rounds=(2,), **changes):
    facts = () if said is None else (REBUILT_CHANGE.said(said),)
    done = line(flow, Stage.VERIFY, round, Outcome.DONE, facts)
    return place_at(flow, Stage.VERIFY, round, line=done, rebuilt_rounds=rebuilt_rounds, **changes)


def test_the_same_change_goes_to_release_accepted_as_the_same_change(flow):
    place = verified(flow, RebuiltChange.THE_SAME)
    assert next_move(place, Outcome.DONE, flow.budget) == MoveTo(
        Stage.RELEASE, 2, accepted_as_the_same_change=True
    )


@pytest.mark.parametrize(
    "said", [RebuiltChange.DIFFERENT, RebuiltChange.COULDNT_BE_COMPARED], ids=lambda one: one.name
)
def test_a_different_change_or_one_not_compared_waits_for_the_client(flow, said):
    assert next_move(verified(flow, said), Outcome.DONE, flow.budget) == WAITS


@pytest.mark.parametrize(
    "said", [RebuiltChange.DIFFERENT, RebuiltChange.COULDNT_BE_COMPARED], ids=lambda one: one.name
)
def test_the_clients_acceptance_of_such_a_round_goes_to_release(flow, said):
    place = verified(flow, said, accepted=True)
    assert next_move(place, Outcome.DONE, flow.budget) == MoveTo(Stage.RELEASE, 2)


def test_a_rebuilt_round_with_no_rebuilt_change_fact_is_refused_by_name(flow):
    unsaid = CantAccept.REBUILT_CHANGE_UNSAID
    with pytest.raises(UnstatedCaseError, match=f"^Verify has its line, and {unsaid.value}$"):
        next_move(verified(flow, None), Outcome.DONE, flow.budget)


def test_the_same_change_in_a_round_that_isnt_rebuilt_is_refused_by_name(flow):
    place = verified(flow, RebuiltChange.THE_SAME, rebuilt_rounds=())
    with pytest.raises(UnstatedCaseError, match="a round that isn't rebuilt"):
        next_move(place, Outcome.DONE, flow.budget)


@pytest.mark.parametrize("rebuilt_rounds", [(2,), ()], ids=["rebuilt", "not rebuilt"])
def test_the_same_change_on_work_something_happened_to_start_is_refused_by_name(
    flow, rebuilt_rounds
):
    place = verified(
        flow,
        RebuiltChange.THE_SAME,
        rebuilt_rounds=rebuilt_rounds,
        door=Door.SOMETHING_HAPPENED,
        approved_by=Approval.A_HOUSE_RULE,
    )
    with pytest.raises(UnstatedCaseError, match="work something happened to start"):
        next_move(place, Outcome.DONE, flow.budget)


def test_the_same_change_with_the_door_unread_names_the_door(flow):
    place = verified(flow, RebuiltChange.THE_SAME, door=None)
    with pytest.raises(UnstatedCaseError, match="^Intake's door couldn't be read$"):
        next_move(place, Outcome.DONE, flow.budget)


def test_the_clients_answer_in_the_round_comes_before_the_same_change(flow):
    """A client's answer the record holds in the round is read first, as it is in any round."""
    place = verified(flow, RebuiltChange.THE_SAME, accepted=True)
    assert next_move(place, Outcome.DONE, flow.budget) == MoveTo(Stage.RELEASE, 2)
