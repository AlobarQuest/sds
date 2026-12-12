"""Rule 23 for the health read before the merge: the ask holds the footprint's address alone, and
no error Release raises on the read holds the reply's text."""

import json

import pytest

from sds.modules.health import call as health
from sds.orchestrator.calls import ModuleCall, Reply
from sds.release.calls import CouldntCheckError, NotByTheModuleError
from tests.release.conftest import CLIENT, MARKER, MODULE_ACTOR
from tests.release.health_before.conftest import HOST, PATH, Before, health_call


def test_rule_23_the_ask_holds_the_footprints_address_alone():
    returned = Before().run()
    assert isinstance(returned.call, ModuleCall)
    assert json.loads(returned.call.ask) == {"host": HOST, "path": PATH}


UNREAD = {
    "not JSON": Reply(by=MODULE_ACTOR, data=MARKER),
    "an unknown answer": Reply(
        by=MODULE_ACTOR, data=json.dumps({"host": HOST, "path": PATH, "answer": MARKER})
    ),
    "a key of its own": Reply(
        by=MODULE_ACTOR,
        data=json.dumps({"host": HOST, "path": PATH, "answer": "passed", MARKER: MARKER}),
    ),
}


@pytest.mark.parametrize("reply", UNREAD.values(), ids=UNREAD.keys())
def test_rule_23_no_error_holds_the_replys_text(reply):
    with pytest.raises(CouldntCheckError) as raised:
        Before().call(health_call(), reply).run()
    assert MARKER not in str(raised.value)


def test_rule_23_a_persons_reply_is_refused_without_its_text():
    reply = Reply(by=CLIENT, data=MARKER)
    before = Before().call(health_call(), reply, stood_in_for=health.MODULE)
    with pytest.raises(NotByTheModuleError) as raised:
        before.run()
    assert MARKER not in str(raised.value)
