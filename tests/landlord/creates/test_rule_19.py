"""Rule 19, the creates' part: a member's app can't reach its instance. A container the landlord
creates on a client's apps network is given host entries for its client's apps alone. Its
instance and the landlord have no public name to give one for, and its Change Manager's isn't
given."""

from tests.landlord.conftest import CLIENT_NAMES
from tests.landlord.creates.conftest import ASKS


def test_rule_19_an_apps_network_container_gets_its_clients_apps_names_alone(creating):
    path, body = ASKS["app"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    given = {each.name for each in created.given[-1]}
    assert given == set(CLIENT_NAMES.of("client-a").apps)
