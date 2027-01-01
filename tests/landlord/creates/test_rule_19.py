"""Rule 19, the creates' part: a member's app can't reach its instance. A container the landlord
creates on a client's apps network is given host entries for its client's apps alone. Its
instance and the landlord have no public name to give one for, and its Change Manager's isn't
given. The landlord creates no app on the instance's network, or under the Change Manager's name."""

import pytest

from tests.landlord.creates.conftest import ASKS


def test_rule_19_an_apps_network_container_gets_its_clients_apps_names_alone(creating):
    path, body = ASKS["app"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    given = {each.name for each in created.given[-1]}
    assert given == {"web-a.example.test"}


@pytest.mark.parametrize(
    "changed",
    [{"network": "client-a-instance"}, {"domains": ["change-manager-a.example.test"]}],
    ids=["the instance's network", "the Change Manager's name"],
)
def test_rule_19_an_app_asked_for_in_the_instances_place_is_refused(creating, changed):
    path, body = ASKS["app"]
    assert creating.ask(path, body(**changed))[:2] == (403, b'{"refused": "not_on_the_list"}')
    assert creating.hosting.created == []
