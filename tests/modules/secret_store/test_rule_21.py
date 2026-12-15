"""Rule 21, the secret store station's part: each act asked again acts once. The station sends the
landlord the very same ask again, which the landlord's contract answers without acting twice: the
same deploy and set, the same launch, the one run of a step, the network closed, and a launch
removed already gone. Acting once is the landlord's, under its contract; the station's part is to
ask the same thing."""

import pytest

from sds.identity_and_secrets import deploy_call, launch_call, launch_run_call, set_call
from sds.identity_and_secrets.landlord_launch import Remove
from tests.identity_and_secrets.landlord.conftest import MERGED, RESOURCE_NAME
from tests.identity_and_secrets.landlord.launch.conftest import ASKED, LAUNCH
from tests.modules.secret_store.conftest import RUN, removing, secret_store_call

SAME_REPLY = {
    "a deploy": deploy_call.ask(RESOURCE_NAME, MERGED),
    "a set": set_call.ask(RESOURCE_NAME, "FEATURE_FLAG", "on"),
    "a start": launch_call.start_ask(ASKED),
    "a run": launch_run_call.run_ask(RUN),
    "a close": launch_run_call.close_ask(LAUNCH),
}


@pytest.mark.parametrize("ask", SAME_REPLY.values(), ids=SAME_REPLY.keys())
def test_rule_21_an_act_asked_again_gives_the_same_reply(station, landlord, ask):
    station.call(secret_store_call(launch_call.start_ask(ASKED)))
    asked = secret_store_call(ask)
    before = len(landlord.sent)
    first, second = station.call(asked), station.call(asked)
    once, again = landlord.sent[before:]
    assert (once.path, once.json) == (again.path, again.json)
    assert first == second
    assert len(landlord.launches) == 1
    assert len(landlord.runs) == (1 if ask == SAME_REPLY["a run"] else 0)


def test_rule_21_a_remove_asked_again_finds_the_launch_already_gone(station, landlord):
    station.call(secret_store_call(launch_call.start_ask(ASKED)))
    first, second = station.call(removing()), station.call(removing())
    answers = [launch_call.read_remove_reply(each.data, LAUNCH).answer for each in (first, second)]
    assert answers == [Remove.REMOVED, Remove.ALREADY_GONE]
    assert (first.deleted, second.deleted) == ((LAUNCH,), ())
