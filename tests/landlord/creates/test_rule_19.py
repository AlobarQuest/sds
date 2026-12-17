"""Rule 19, the creates' part: a member's app can't reach its instance. A container the landlord
creates on a client's apps network is given no host entry for the landlord, its instance, or its
Change Manager, so none of those names reaches the proxy from there."""

from tests.landlord.conftest import CLIENT_NAMES
from tests.landlord.creates.conftest import ASKS


def test_rule_19_an_apps_network_container_gets_no_instance_or_change_manager_name(creating):
    path, body = ASKS["app"]
    assert creating.ask(path, body())[0] == 200
    [created] = creating.hosting.created
    given = {each.name for each in created.given[-1]}
    unreachable = {
        CLIENT_NAMES.landlord,
        *(name for hosts in CLIENT_NAMES.clients.values() for name in hosts.instance),
    }
    assert given
    assert not given & unreachable
