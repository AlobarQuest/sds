"""The secret store station takes a rotation's steps, when the wiring joins the rotation: each call
names what its step acts on, and the reply names it only when the step was done (rule 25)."""

import pytest

from sds.identity_and_secrets.rotation_call import Outcome, Step, ask, read_reply
from sds.modules.secret_store.station import SecretStoreStation
from tests.identity_and_secrets.rotation.conftest import NEW, SECRET, WORK, made
from tests.identity_and_secrets.rotation.conftest import client as client
from tests.identity_and_secrets.rotation.conftest import world as world
from tests.modules.secret_store.conftest import ACTOR, NOW, secret_store_call


@pytest.fixture
def rotating(caller, world):
    return SecretStoreStation(ACTOR, caller, clock=lambda: NOW, rotation=world.rotations)


def test_make_acts_on_the_secret_and_replies_with_the_temporary(rotating, world):
    reply = rotating.call(_work(secret_store_call(ask(Step.MAKE, SECRET), may_act_on=(SECRET,))))

    answer = read_reply(Step.MAKE, SECRET, None, reply.data)
    assert answer.outcome is Outcome.DONE
    assert answer.temporary in world.vault.temporaries
    assert answer.new == NEW.fingerprint
    assert (reply.acted_on, reply.deleted) == ((SECRET,), ())


def test_delete_names_the_temporary_it_deleted(rotating, world):
    temporary = made(world)
    call = secret_store_call(
        ask(Step.DELETE, SECRET, temporary), may_act_on=(temporary,), may_delete=(temporary,)
    )

    reply = rotating.call(_work(call))

    assert (reply.acted_on, reply.deleted) == ((temporary,), (temporary,))
    assert temporary not in world.vault.temporaries


def test_a_step_not_done_names_nothing_acted_on(rotating, world):
    temporary = made(world)
    world.vault.main.clear()
    call = secret_store_call(
        ask(Step.SWITCH, SECRET, temporary, NEW.fingerprint, "a-copy", NEW.fingerprint),
        may_act_on=(SECRET,),
    )

    reply = rotating.call(_work(call))

    assert read_reply(Step.SWITCH, SECRET, temporary, reply.data).outcome is Outcome.NOT_PUT_BACK
    assert (reply.acted_on, reply.deleted) == ((), ())


@pytest.mark.parametrize(
    ("step", "may_act_on", "may_delete"),
    [
        (Step.SWITCH, (), ()),
        (Step.CONFIRM, (SECRET,), ()),
        (Step.DELETE, ("temporary-1",), ()),
        (Step.CHECK, (SECRET,), (SECRET,)),
    ],
)
def test_a_call_that_doesnt_name_what_its_step_acts_on_is_refused(
    rotating, world, step, may_act_on, may_delete
):
    new, kept = (
        (NEW.fingerprint, ("a-copy", NEW.fingerprint))
        if step is Step.SWITCH
        else (None, (None, None))
    )
    call = secret_store_call(
        ask(step, SECRET, "temporary-1", new, *kept), may_act_on=may_act_on, may_delete=may_delete
    )

    with pytest.raises(ValueError, match="rotation's step"):
        rotating.call(_work(call))
    assert world.vault.asked == []


def test_with_no_rotation_joined_a_rotations_step_is_refused(station):
    with pytest.raises(ValueError, match="no rotation"):
        station.call(secret_store_call(ask(Step.MAKE, SECRET), may_act_on=(SECRET,)))


def _work(asked):
    """The call, asked for the rotation's work."""
    return type(asked)(**{**vars(asked), "work": WORK})
