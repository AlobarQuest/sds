"""A put-back of Change Manager's credential over the made-up world of a rotation: the same store,
landlord, and Change Manager, the record the rotation's work is on, and one turn between the two.
Nothing here is real, and no value is a credential."""

from dataclasses import dataclass, field

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.placing_turn import SETTLES, PlacingTurn, SwitchInTurn
from sds.identity_and_secrets.put_back import PutBack
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from sds.orchestrator.stop import Switch
from tests.identity_and_secrets.rotation.conftest import CONTAINER, Vault, World
from tests.identity_and_secrets.rotation.conftest import client as client
from tests.identity_and_secrets.rotation.conftest import world as world
from tests.members_and_directives.rotation.conftest import RotationFlow

INSTANCE = Actor(ActorKind.INSTANCE, "instance-a")
WRONG = SecretValue("made-up-wrong-credential")


class Seconds:
    """A clock that goes forward only when a test says."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


@dataclass
class Stop:
    """The Warden's stop, which keeps what the store had been asked at each ask of it."""

    vault: Vault
    switch: Switch = Switch.CLEAR
    asked_after: list[list[str]] = field(default_factory=list)

    def ask(self, stage):
        self.asked_after.append(list(self.vault.asked))
        return self.switch


@dataclass
class Scene:
    world: World
    flow: RotationFlow
    put_back: PutBack
    turn: PlacingTurn
    seconds: Seconds
    stop: Stop
    checks: list[Answer]

    @property
    def placed(self):
        return self.world.change_manager.placed

    @property
    def places(self):
        return self.world.change_manager.places

    def replace_the_container(self):
        """Change Manager holds no value the instance takes, as in a new container."""
        self.world.change_manager.placed = WRONG


def settled(turn, seconds):
    """Nothing an earlier process asked can land any more."""
    with turn.for_a_switch() as its_turn:
        assert not its_turn
    seconds.now += SETTLES


@pytest.fixture
def scene(world):
    """`checks` gives the fresh check's answers in turn, in place of the real one's, while it holds
    any."""
    flow, seconds, checks = RotationFlow(world), Seconds(), []
    flow.report(WhyRotate.EXPOSED)
    turn, stop = PlacingTurn(seconds), Stop(world.vault)
    settled(turn, seconds)
    flow.modules = {MODULE: SwitchInTurn(flow.modules[MODULE], turn)}

    def taken():
        return checks.pop(0) if checks else world.instance.opens(world.change_manager.placed)

    put_back = PutBack(
        by=INSTANCE,
        store=world.vault,
        works=flow.record,
        place=lambda *asked: world.change_manager.place(*asked),
        container=CONTAINER,
        taken=taken,
        stop=stop,
        turn=turn,
    )
    return Scene(world, flow, put_back, turn, seconds, stop, checks)
