"""Putting Change Manager's credential back: the value the store holds is placed again and checked
afresh, and nothing is placed while a rotation of it may be switching."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.placing_turn import SETTLES, PlacingTurn, SwitchInTurn
from sds.identity_and_secrets.put_back import PutBackAnswer
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from tests.identity_and_secrets.rotation.conftest import NEW, OLD
from tests.members_and_directives.rotation.conftest import WARDEN


def test_a_wrong_value_is_replaced_with_the_stores(scene):
    scene.replace_the_container()

    assert scene.put_back.run() is PutBackAnswer.BACK
    assert scene.placed == OLD


@pytest.mark.parametrize(
    ("trouble", "expected"),
    [("refuse", PutBackAnswer.REFUSED), ("fail", PutBackAnswer.COULDNT_PLACE)],
)
def test_a_place_that_isnt_placed_is_said_so(scene, trouble, expected):
    scene.replace_the_container()
    getattr(scene.world.change_manager, trouble).add(OLD.reveal())

    assert scene.put_back.run() is expected


@pytest.mark.parametrize(
    ("checked", "expected"),
    [
        (Answer.FAILED, PutBackAnswer.STILL_REFUSED),
        (Answer.COULDNT_CHECK, PutBackAnswer.UNSURE),
    ],
)
def test_the_landlords_word_is_never_taken_for_the_check(scene, checked, expected):
    scene.checks.append(checked)

    assert scene.put_back.run() is expected
    assert scene.places == [OLD]


def test_a_store_that_doesnt_give_the_value_places_nothing(scene):
    scene.world.vault.fail.add("read")

    assert scene.put_back.run() is PutBackAnswer.NO_VALUE
    assert scene.places == []


def test_a_record_that_cant_be_read_places_nothing(scene, monkeypatch):
    def broken(work):
        raise OSError("made-up")

    monkeypatch.setattr(scene.flow.record, "entries", broken)

    assert scene.put_back.run() is PutBackAnswer.ROTATING
    assert scene.places == []


def test_a_rotation_that_hasnt_asked_for_its_switch_holds_nothing_back(scene):
    scene.flow.run_to(Stage.VERIFY)
    scene.replace_the_container()

    assert scene.put_back.run() is PutBackAnswer.BACK
    assert scene.placed == OLD


def test_nothing_is_placed_while_a_switch_has_the_turn(scene):
    """Even with no switch in the record: the record can say that the work ended before the switch
    it asked for has."""
    with scene.turn.for_a_switch() as its_turn:
        assert its_turn
        assert scene.put_back.run() is PutBackAnswer.ROTATING
    assert scene.places == []


def test_a_new_process_holds_its_first_switch_until_an_earlier_ones_place_cant_land(scene):
    """The process before it may have stopped while the landlord was placing the older value."""
    after_a_start = PlacingTurn(scene.seconds)
    [(module, in_turn)] = scene.flow.modules.items()
    scene.flow.modules = {module: SwitchInTurn(in_turn, after_a_start)}

    assert scene.flow.run().kind is StepKind.WAITING
    scene.seconds.now += SETTLES - 1
    assert scene.flow.run().kind is StepKind.WAITING
    assert scene.places == []

    scene.seconds.now += 1
    assert scene.flow.run().kind is StepKind.FINISHED
    assert scene.placed == NEW


def asked_for_its_switch(scene):
    """The rotation up to its switch's ask, in the record with no reply, as a runner that stopped
    there leaves it: it may have placed the new value."""
    with scene.turn.for_a_put_back() as taken:
        assert taken
        assert scene.flow.run().kind is StepKind.WAITING


def test_nothing_is_placed_from_the_switchs_ask_until_the_rotation_ends(scene):
    asked_for_its_switch(scene)
    scene.replace_the_container()
    assert scene.put_back.run() is PutBackAnswer.ROTATING
    assert scene.places == []

    assert scene.flow.run().kind is StepKind.FINISHED
    assert scene.placed == NEW

    scene.replace_the_container()
    assert scene.put_back.run() is PutBackAnswer.BACK
    assert scene.placed == NEW


def test_a_switch_that_put_the_old_value_back_still_holds_until_the_rotation_ends(scene):
    scene.world.change_manager.healthy = Answer.FAILED
    assert scene.flow.run().kind is StepKind.STOPPED
    before = list(scene.places)
    assert before[-1] == OLD

    assert scene.put_back.run() is PutBackAnswer.ROTATING
    assert scene.places == before


def test_a_rotation_that_starts_while_a_place_is_under_way_ends_with_the_new_value(
    scene, monkeypatch
):
    change_manager = scene.world.change_manager
    place, during = change_manager.place, []

    def rotates_meanwhile(container, name, value):
        monkeypatch.setattr(change_manager, "place", place)
        during.append(scene.flow.run().kind)
        return place(container, name, value)

    monkeypatch.setattr(change_manager, "place", rotates_meanwhile)
    scene.replace_the_container()

    assert scene.put_back.run() is PutBackAnswer.BACK
    assert during == [StepKind.WAITING]
    assert scene.places == [OLD]

    assert scene.flow.run().kind is StepKind.FINISHED
    assert scene.places == [OLD, NEW]
    assert scene.placed == NEW


def test_a_place_with_no_answer_holds_the_switch_until_it_cant_land_any_more(scene):
    scene.world.change_manager.fail.add(OLD.reveal())
    assert scene.put_back.run() is PutBackAnswer.COULDNT_PLACE

    scene.seconds.now += SETTLES - 1
    assert scene.flow.run().kind is StepKind.WAITING
    assert scene.places == [OLD]

    scene.seconds.now += 1
    assert scene.flow.run().kind is StepKind.FINISHED
    assert scene.placed == NEW


def test_a_place_that_raises_holds_the_switch_as_one_with_no_answer_does(scene, monkeypatch):
    def lost(*_asked):
        raise ConnectionError

    with monkeypatch.context() as broken:
        broken.setattr(scene.world.change_manager, "place", lost)
        with pytest.raises(ConnectionError):
            scene.put_back.run()

    scene.seconds.now += SETTLES - 1
    assert scene.flow.run().kind is StepKind.WAITING
    assert scene.places == []

    scene.seconds.now += 1
    assert scene.flow.run().kind is StepKind.FINISHED
    assert scene.placed == NEW


def test_nothing_is_placed_for_a_stuck_rotation_until_the_warden_closes_it(scene):
    """The switch lost its temporary secret, and the old value couldn't be put back."""
    asked_for_its_switch(scene)
    vault, change_manager = scene.world.vault, scene.world.change_manager
    vault.temporaries.clear()
    change_manager.placed = NEW
    change_manager.refuse.add(OLD.reveal())
    assert scene.flow.run().kind is StepKind.STUCK
    change_manager.refuse.clear()
    before = list(scene.places)
    assert scene.put_back.run() is PutBackAnswer.ROTATING
    assert scene.places == before

    place = scene.flow.stands
    scene.flow.record.add(
        Closed(
            work=place.work, stage=place.stage, round=place.round, by=WARDEN, at=place.arrived_at
        )
    )
    assert scene.flow.run().kind is StepKind.FINISHED

    assert scene.put_back.run() is PutBackAnswer.BACK
    assert scene.placed == OLD


def test_a_temporary_secret_lost_at_the_switch_holds_the_put_back_until_the_next_round_ends(scene):
    asked_for_its_switch(scene)
    scene.world.vault.temporaries.clear()
    scene.flow.step_until(lambda: scene.flow.stands.round == 2)
    before = list(scene.places)
    assert scene.put_back.run() is PutBackAnswer.ROTATING
    assert scene.places == before

    assert scene.flow.run().kind is StepKind.FINISHED
    scene.replace_the_container()
    assert scene.put_back.run() is PutBackAnswer.BACK
    assert scene.placed == NEW
