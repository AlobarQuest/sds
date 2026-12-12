"""Rule 25 for the health read before the merge: the call goes to the health module, names only the
footprint's health address, may act on nothing, and may delete nothing. A reply that acted on
anything is refused."""

import pytest

from sds.modules.health import call as health
from sds.orchestrator.calls import ModuleCall
from sds.release.calls import ActedOnError
from tests.release.conftest import MEMBER
from tests.release.health_before.conftest import (
    COULDNT,
    HOST,
    PATH,
    Before,
    health_call,
    health_reply,
)


@pytest.mark.parametrize("before", [Before(), Before().health(COULDNT)], ids=["first", "again"])
def test_rule_25_the_call_names_only_the_health_address_and_acts_on_nothing(before):
    returned = before.run()
    assert isinstance(returned.call, ModuleCall)
    assert returned.call.module == health.MODULE
    assert health.asked(returned.call.ask) == (HOST, PATH)
    assert (returned.call.may_act_on, returned.call.may_delete) == ((), ())


def test_rule_25_a_reply_that_acted_on_the_member_is_refused():
    before = Before().call(health_call(), health_reply(acted_on=(MEMBER,)))
    with pytest.raises(ActedOnError):
        before.run()
