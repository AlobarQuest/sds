"""Rule 16 for the sets: a set's reply is read only when the module itself gave it."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.release.calls import NotByTheModuleError
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import THE_PART
from tests.release.after_the_merge.sets.conftest import FIRST, SET_FIRST, headed, set_reply
from tests.release.conftest import WORK

PERSON = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")


def test_rule_16_a_set_a_person_replied_to_raises_by_name():
    at = headed().reply(set_reply(FIRST, by=PERSON), name=SET_FIRST, stood_in_for="a person")
    with pytest.raises(NotByTheModuleError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value).startswith(f"{WORK}: the set's reply isn't by its module itself")
