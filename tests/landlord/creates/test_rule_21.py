"""Rule 21, the creates' part: a create asked again under a name already on the client's list
answers that resource, and nothing second is created. A create left unfinished is finished by
asking again: with the resource Coolify holds under its name, or, when Coolify holds none, by
creating it then."""

import json

import pytest

from sds.landlord.app_sources import own_app
from sds.landlord.create_asks import SETTLE
from sds.landlord.created import read_records
from sds.landlord.journal import Journal
from sds.landlord.vendors import AppBranch, AppSource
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


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_rule_21_a_create_asked_again_after_coolifys_reply_was_lost_finishes_it(creating, kind):
    path, body = ASKS[kind]
    creating.hosting.losing_replies = True
    assert creating.ask(path, body()) == (503, b"")
    creating.hosting.losing_replies = False
    status, reply = creating.ask(path, body())
    assert (status, json.loads(reply)) == (200, {"resource": body()["resource"]})
    [made] = creating.hosting.created
    [recorded] = read_records(creating.launches.journal).whole.values()
    assert recorded["uuid"] == made.uuid


def test_rule_21_a_finished_create_reaches_the_resource_coolify_held(creating):
    creating.hosting.losing_replies = True
    creating.ask(ASKS["app"][0], app_body())
    creating.hosting.losing_replies = False
    creating.ask(ASKS["app"][0], app_body())
    made = creating.hosting.created[0].uuid
    own = own_app(creating.launches.journal, "client-a", "a-new-app")
    assert own is not None
    source = AppSource(AppBranch("made-up-owner/a-web", "main"), "", "Dockerfile")
    assert (own.uuid, own.source) == (made, source)


@pytest.mark.parametrize("kind", sorted(ASKS))
def test_rule_21_a_create_asked_again_that_coolify_never_made_is_made_once(creating, kind):
    path, body = ASKS[kind]
    creating.hosting.failing_creates = True
    assert creating.ask(path, body()) == (503, b"")
    creating.hosting.failing_creates = False
    creating.launches.now.move(SETTLE.total_seconds() + 1)
    assert creating.ask(path, body())[0] == 200
    assert creating.ask(path, body())[0] == 200
    assert len(creating.hosting.created) == 1


def test_rule_21_an_unfinished_create_coolify_cant_be_asked_about_stays_held(creating):
    creating.hosting.failing_creates = True
    creating.ask(ASKS["app"][0], app_body())
    creating.hosting.failing_creates = False
    creating.launches.now.move(SETTLE.total_seconds() + 1)
    creating.hosting.failing_lookups = True
    assert creating.ask(ASKS["app"][0], app_body()) == (503, b"")
    assert read_records(creating.launches.journal).whole["a-new-app"]["uuid"] is None
    assert creating.hosting.created == []


def test_rule_21_an_unfinished_create_asked_again_before_it_settles_creates_nothing(creating):
    creating.hosting.failing_creates = True
    creating.ask(ASKS["app"][0], app_body())
    creating.hosting.failing_creates = False
    creating.launches.now.move(SETTLE.total_seconds() - 1)
    assert creating.ask(ASKS["app"][0], app_body()) == (503, b"")
    assert read_records(creating.launches.journal).whole["a-new-app"]["uuid"] is None
    assert creating.hosting.created == []
