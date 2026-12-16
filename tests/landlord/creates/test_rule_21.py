"""Rule 21, the creates' part: a create asked again under a name already on the client's list
answers that resource, and nothing second is created."""

import json

import pytest

from sds.landlord.journal import Journal
from tests.landlord.creates.conftest import ASKS, app_body


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_rule_21_a_create_asked_again_answers_the_one_resource(creating, kind):
    path, body = ASKS[kind]
    first, second = creating.ask(path, body()), creating.ask(path, body())
    assert first == second
    assert (first[0], json.loads(first[1])) == (200, {"resource": body()["resource"]})
    assert len(creating.hosting.created) == 1


def test_rule_21_a_create_asked_again_after_a_restart_answers_the_one_resource(creating, tmp_path):
    creating.ask(ASKS["app"][0], app_body())
    creating.launches.journal = Journal(tmp_path / "state")
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    assert len(creating.hosting.created) == 1


def test_rule_21_a_name_already_listed_by_hand_answers_that_app(creating):
    status, reply = creating.ask(ASKS["app"][0], app_body(resource="a-web-app"))
    assert (status, json.loads(reply)) == (200, {"resource": "a-web-app"})
    assert creating.hosting.created == []


def test_rule_21_a_name_the_client_holds_as_another_kind_is_refused(creating):
    assert creating.ask(ASKS["app"][0], app_body(resource="shared-name"))[0] == 200
    database = ASKS["database"]
    assert creating.ask(database[0], database[1](resource="shared-name"))[0] == 403
    assert len(creating.hosting.created) == 1


def test_rule_21_an_apps_name_asked_as_change_manager_is_refused(creating):
    assert creating.ask(ASKS["app"][0], app_body(resource="shared-name"))[0] == 200
    change_manager = ASKS["change manager"]
    assert creating.ask(change_manager[0], change_manager[1](resource="shared-name"))[0] == 403
    assert len(creating.hosting.created) == 1
