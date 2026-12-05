"""Rule 16 at Release: a write's reply by a person standing in for the GitHub module is refused.
SDS doesn't take a person's word that a merge landed, whatever the reply says."""

import pytest

from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.actors import Actor, ActorKind
from sds.release.stage import NotByTheModuleError
from tests.release.conftest import ANSWERS, CLIENT, MEMBER, AtRelease, put_reply


@pytest.mark.parametrize("name", ANSWERS)
def test_rule_16_a_persons_reply_is_refused_whatever_it_says(name):
    acted_on = (MEMBER,) if name in ("done", "already there") else ()
    reply = put_reply(ANSWERS[name], acted_on=acted_on, by=CLIENT)
    AtRelease().reply(reply, stood_in_for=MODULE).raised(NotByTheModuleError)


def test_rule_16_a_reply_by_a_module_that_stood_in_is_refused():
    reply = put_reply(ANSWERS["done"])
    AtRelease().reply(reply, stood_in_for=MODULE).raised(NotByTheModuleError)


def test_rule_16_a_reply_by_another_kind_of_actor_is_refused():
    reply = put_reply(ANSWERS["done"], by=Actor(ActorKind.WARDEN, "the Warden"))
    AtRelease().reply(reply).raised(NotByTheModuleError)


def test_rule_16_a_person_standing_in_on_the_conveyor_is_refused(releasing):
    flow = releasing.flow
    del flow.modules[MODULE]
    flow.person.script = lambda placed: put_reply(ANSWERS["done"], by=flow.client)
    releasing.to_the_reply()
    [called] = releasing.calls()
    [replied] = releasing.replies()
    assert (called.stands_in_for, replied.stood_in_for) == (MODULE, MODULE)
    releasing.raised(NotByTheModuleError)
    assert flow.module.placed == []
