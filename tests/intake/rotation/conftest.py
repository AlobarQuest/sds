"""The Warden's ask for a rotation, sent through its door over a record in memory, with rotations of
the same secret as far along as a test puts them. Every name here is made up."""

from datetime import timedelta

import pytest

from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.intake.wardens_ask import ask_for_a_rotation, name_of
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from tests.members_and_directives.rotation.conftest import NOW, SECRET
from tests.members_and_directives.rotation.conftest import client as client
from tests.members_and_directives.rotation.conftest import flow as flow
from tests.members_and_directives.rotation.conftest import world as world

A_MINUTE = timedelta(minutes=1)
WARDEN = "a made-up Warden"


@pytest.fixture
def ask(flow):
    """Sends an ask made at `asked`, and gives Intake's answer."""

    def send(asked=NOW, *, at=None, by=WARDEN, secret=SECRET, name=None):
        client = flow.world.vault.client
        return ask_for_a_rotation(
            flow.record,
            client,
            whose=client.name,
            secret=secret,
            ask=name_of(asked) if name is None else name,
            by=by,
            at=at or asked,
        )

    return send


@pytest.fixture
def send(flow):
    """Sends a fact to the door itself, for any reason and by anyone."""

    def sends(why, by, asked=None):
        client = flow.world.vault.client
        fact = RotationFact(
            client=client.name,
            secret=SECRET,
            why=why,
            fact="a made-up fact",
            by=Actor(by, "a made-up name"),
            at=NOW,
            asked=asked,
        )
        return a_secret_to_rotate(flow.record, client, fact)

    return sends


EACH_REASON = {
    WhyRotate.EXPOSED: ActorKind.MODULE,
    WhyRotate.PAST_ITS_AGE: ActorKind.MODULE,
    WhyRotate.THE_WARDEN_ASKED: ActorKind.WARDEN,
}
