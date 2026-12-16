"""Rule 18, the creates' part: the landlord creates only for the asking client, on its own
knowledge. Another client's network or repository is the one refusal, as is a name another client
holds; nothing is created."""

import json

import pytest

from tests.landlord.creates.conftest import ASKS, app_body

REFUSAL = {"refused": "not_on_the_list"}


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_rule_18_another_clients_network_is_refused(creating, kind):
    path, body = ASKS[kind]
    for network in ("client-b-apps", "client-b-instance", "made-up-network"):
        status, reply = creating.ask(path, body(network=network))
        assert (status, json.loads(reply)) == (403, REFUSAL)
    assert creating.hosting.created == []


def test_rule_18_each_kind_is_created_only_on_the_network_its_kind_goes_on(creating):
    assert creating.ask(ASKS["app"][0], app_body(network="client-a-instance"))[0] == 403
    change_manager = ASKS["change manager"]
    assert creating.ask(change_manager[0], change_manager[1](network="client-a-apps"))[0] == 403
    assert creating.hosting.created == []


def test_rule_18_another_clients_repository_is_refused(creating):
    status, reply = creating.ask(ASKS["app"][0], app_body(repository="b-web"))
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert creating.hosting.created == []


@pytest.mark.parametrize("held", ["b-web-app", "b-web", "client-b-apps"])
def test_rule_18_a_name_another_client_holds_is_refused(creating, held):
    status, reply = creating.ask(ASKS["app"][0], app_body(resource=held))
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert creating.hosting.created == []


def test_rule_18_a_name_another_client_created_is_refused(creating):
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    other = app_body(repository="b-web", network="client-b-apps")
    assert creating.ask(ASKS["app"][0], other, client="client-b")[0] == 403
    assert len(creating.hosting.created) == 1
