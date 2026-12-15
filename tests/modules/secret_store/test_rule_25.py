"""Rule 25, the secret store station's part: an act goes ahead only when its call names what it may
act on, and a launch is removed only when its call names that launch as what it deletes. An ask
that names a launch and nothing to delete closes the launch's network, and never removes it."""

import pytest

from sds.identity_and_secrets import deploy_call, launch_call, launch_run_call, set_call
from tests.identity_and_secrets.landlord.conftest import MERGED, RESOURCE_NAME
from tests.identity_and_secrets.landlord.launch.conftest import ASKED, LAUNCH, OTHER_LAUNCH
from tests.modules.secret_store.conftest import MEMBER, RUN, secret_store_call

ACTS = {
    "a deploy": deploy_call.ask(RESOURCE_NAME, MERGED),
    "a set": set_call.ask(RESOURCE_NAME, "FEATURE_FLAG", "on"),
    "a start": launch_call.start_ask(ASKED),
    "a run": launch_run_call.run_ask(RUN),
    "a close or a remove": launch_call.remove_ask(LAUNCH),
}


@pytest.mark.parametrize("ask", ACTS.values(), ids=ACTS.keys())
def test_rule_25_an_act_whose_call_names_nothing_to_act_on_is_refused_sending_nothing(
    station, landlord, ask
):
    with pytest.raises(ValueError):
        station.call(secret_store_call(ask, may_act_on=()))
    assert landlord.sent == []


@pytest.mark.parametrize(
    "may_delete", [(OTHER_LAUNCH,), (LAUNCH, OTHER_LAUNCH)], ids=["another", "one more"]
)
def test_rule_25_a_remove_that_doesnt_name_only_its_launch_is_refused_sending_nothing(
    station, landlord, may_delete
):
    asked = secret_store_call(
        launch_call.remove_ask(LAUNCH), may_act_on=(MEMBER, *may_delete), may_delete=may_delete
    )
    with pytest.raises(ValueError):
        station.call(asked)
    assert landlord.sent == []


def test_rule_25_a_remove_whose_call_doesnt_name_its_launch_to_act_on_is_refused(station, landlord):
    asked = secret_store_call(
        launch_call.remove_ask(LAUNCH), may_act_on=(MEMBER,), may_delete=(LAUNCH,)
    )
    with pytest.raises(ValueError):
        station.call(asked)
    assert landlord.sent == []


def test_rule_25_a_launch_call_naming_its_launch_to_act_on_and_nothing_to_delete_is_refused(
    station, landlord
):
    asked = secret_store_call(launch_call.remove_ask(LAUNCH), may_act_on=(MEMBER, LAUNCH))
    with pytest.raises(ValueError):
        station.call(asked)
    assert landlord.sent == []


@pytest.mark.parametrize(
    "ask", [ask for name, ask in ACTS.items() if name != "a close or a remove"]
)
def test_rule_25_any_other_call_naming_something_to_delete_is_refused(station, landlord, ask):
    asked = secret_store_call(ask, may_act_on=(MEMBER, LAUNCH), may_delete=(LAUNCH,))
    with pytest.raises(ValueError):
        station.call(asked)
    assert landlord.sent == []
