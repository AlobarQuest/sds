"""SDS's same-change check accepting a rebuilt round (D-136 A): a machine's acceptance (rule 31), at
Release, by the instance, naming the earlier round whose client acceptance it matched."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Accepted, AcceptedAsTheSameChange, AcceptedByCheck
from sds.orchestrator.stages import Stage


def entry(flow, **changed):
    values = {
        "work": flow.work,
        "stage": Stage.RELEASE,
        "round": 3,
        "by": flow.instance,
        "matched_round": 2,
    }
    return AcceptedAsTheSameChange(**(values | changed), at=flow.now)


def test_it_names_the_round_it_matched(flow):
    assert entry(flow).matched_round == 2
    assert entry(flow, round=2, matched_round=1).matched_round == 1


@pytest.mark.parametrize("matched_round", [0, -1, 3, 4])
def test_a_round_that_is_not_an_earlier_one_is_refused(flow, matched_round):
    with pytest.raises(ValueError, match="an earlier round"):
        entry(flow, matched_round=matched_round)


@pytest.mark.parametrize("matched_round", [True, "1", 1.0, None])
def test_a_round_that_is_not_a_whole_number_is_refused(flow, matched_round):
    with pytest.raises(ValueError, match="an earlier round"):
        entry(flow, matched_round=matched_round)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.RELEASE])
def test_it_is_refused_at_any_stage_but_release(flow, stage):
    with pytest.raises(ValueError, match="its stage is Release"):
        entry(flow, stage=stage)


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_it_is_refused_by_any_actor_but_the_instance(flow, kind):
    with pytest.raises(ValueError, match="can't be by"):
        entry(flow, by=Actor(kind, "someone"))


def test_its_key_has_no_name_so_a_round_holds_one(flow):
    assert entry(flow).name == ""
    assert entry(flow, matched_round=1).key == entry(flow).key
    assert entry(flow, round=4).key != entry(flow).key


def test_it_is_a_kind_of_its_own_never_the_clients(flow):
    made = entry(flow)
    assert not isinstance(made, (Accepted, AcceptedByCheck))
    assert not issubclass(Accepted, AcceptedAsTheSameChange)
    assert not issubclass(AcceptedByCheck, AcceptedAsTheSameChange)
    accepted = Accepted(work=flow.work, stage=Stage.RELEASE, round=3, by=flow.client, at=flow.now)
    assert made.key != accepted.key
