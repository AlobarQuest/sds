"""Rule 18, the creates' part: the landlord creates only for the asking client, on its own
knowledge. Another client's network or repository is the one refusal, as is a name another client
holds; nothing is created. An unfinished create is finished only with a resource in the client's
own Coolify project and environment."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.landlord.client_list import good_clients
from sds.landlord.clients import ListError
from sds.landlord.create_asks import SETTLE
from sds.landlord.created import APP, DATABASE, created_record, read_records
from sds.landlord.vendors import NewResource
from tests.landlord.conftest import COMMIT, log_lines
from tests.landlord.creates.conftest import (
    ASKS,
    HOSTED_LIST,
    Created,
    app_body,
    change_manager_body,
)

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


@pytest.mark.parametrize(
    "path, body",
    [
        # Another client's app's domain, and its own Change Manager's, asked for an app.
        (ASKS["app"][0], app_body(domains=["web-b.example.test"])),
        (ASKS["app"][0], app_body(domains=["web-a.example.test", "change-manager-a.example.test"])),
        # Its own app's domain asked for its Change Manager.
        (ASKS["change manager"][0], change_manager_body(domains=["web-a.example.test"])),
        (ASKS["app"][0], app_body(domains=["made-up.example.test"])),
    ],
)
def test_rule_18_a_domain_not_the_clients_own_for_the_kind_is_refused(creating, path, body):
    status, reply = creating.ask(path, body)
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert creating.hosting.created == []


@pytest.mark.parametrize("kind", ["app", "change manager"])
@pytest.mark.parametrize(
    "domain",
    ["instance-a.example.test", "instance-b.example.test", "landlord.example.test"],
)
def test_rule_18_a_domain_that_belongs_to_an_instance_or_the_landlord_is_refused(
    creating, kind, domain
):
    path, body = ASKS[kind]
    own = {"app": "web-a.example.test", "change manager": "change-manager-a.example.test"}[kind]
    for domains in ([domain], [own, domain]):
        status, reply = creating.ask(path, body(domains=domains))
        assert (status, json.loads(reply)) == (403, REFUSAL)
    assert creating.hosting.created == []


@pytest.mark.parametrize("kind", ["app", "change manager"])
@pytest.mark.parametrize("name", ["client-a-instance", "landlord-a1"])
def test_rule_18_a_private_hosts_container_name_is_never_a_domain(creating, kind, name):
    path, body = ASKS[kind]
    assert creating.ask(path, body(domains=[name]))[0] == 400
    assert creating.hosting.created == []


@pytest.mark.parametrize("kind", ["app", "change manager"])
@pytest.mark.parametrize(
    "written",
    ["{upper}", "{own}.", "{own}:8443", "{own}/admin", "{own},other.example.test", "{own},{own}"],
    ids=["uppercase", "trailing dot", "port", "path", "comma list", "itself twice"],
)
def test_rule_18_the_clients_own_domain_written_another_way_is_refused(creating, kind, written):
    path, body = ASKS[kind]
    own = {"app": "web-a.example.test", "change manager": "change-manager-a.example.test"}[kind]
    domain = written.format(own=own, upper=own.upper())
    for domains in ([domain], [own, domain]):
        assert creating.ask(path, body(domains=domains)) == (400, b"")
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


def test_rule_18_a_client_taken_off_the_list_reaches_nothing_it_created(creating):
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    tables = creating.paths["clients"].read_text().split("\n\n")
    kept = [table for table in tables if "[clients.client-a" not in table]
    creating.paths["clients"].write_text("\n\n".join(kept))
    deploy = {"resource": "a-new-app", "commit": COMMIT}
    assert creating.ask(DEPLOY_PATH, deploy)[0] == 403
    assert creating.hosting.deployed == []


def test_rule_18_two_clients_asking_one_free_name_at_once_create_it_once(creating):
    slow = creating.hosting._create

    def slowly(*given):
        time.sleep(0.2)
        return slow(*given)

    creating.hosting._create = slowly
    other = app_body(resource="one-name", repository="b-web", network="client-b-apps")
    asks = [("client-a", app_body(resource="one-name")), ("client-b", other)]
    with ThreadPoolExecutor(2) as pool:
        statuses = sorted(
            pool.map(lambda each: creating.ask(ASKS["app"][0], each[1], client=each[0])[0], asks)
        )
    assert statuses == [200, 403]
    assert len(creating.hosting.created) == 1


def test_rule_18_a_create_asked_again_for_a_client_taken_off_the_list_is_refused(creating):
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    tables = creating.paths["clients"].read_text().split("\n\n")
    kept = [table for table in tables if "[clients.client-a" not in table]
    creating.paths["clients"].write_text("\n\n".join(kept))
    status, reply = creating.ask(ASKS["app"][0], app_body())
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert len(creating.hosting.created) == 1


def test_rule_18_an_unfinished_create_never_takes_a_resource_of_its_name_from_another_project(
    creating,
):
    hosting = creating.hosting
    hosting.failing_creates = True
    creating.ask(ASKS["app"][0], app_body())
    hosting.failing_creates = False
    elsewhere = NewResource("a-new-app", "projectb", "production", "serverone", "d", 1, 1)
    hosting.created.append(Created("app", elsewhere, (), "someoneelses1"))
    creating.launches.now.move(SETTLE.total_seconds() + 1)
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    record = read_records(creating.launches.journal).whole["a-new-app"]
    assert record["uuid"] != "someoneelses1"
    assert [each.new.project for each in hosting.created] == ["projectb", "projecta"]


@pytest.mark.parametrize(
    ("old", "new", "key"),
    [
        ("appuuidb1", "appuuida1", "apps.b-web-app"),
        ("made-up-owner/b-web", "made-up-owner/a-web", "repositories.b-web.repository"),
        ("made-up-owner/b-web", "Made-Up-Owner/A-Web.git", "repositories.b-web.repository"),
        ("projectb", "projecta", "hosting.project"),
        ("destinationb1", "destinationa1", "hosting.apps_destination"),
        ("destinationb1", "destinationa2", "hosting.apps_destination"),
        ("destinationb2", "destinationa1", "hosting.instance_destination"),
        ("client-b-apps", "client-a-apps", "hosting.apps_network"),
        ("web-b.example.test", "web-a.example.test", "public_names.apps"),
        ("web-b.example.test", "change-manager-a.example.test", "public_names.apps"),
    ],
)
def test_rule_18_a_list_that_gives_two_clients_one_resource_is_refused_by_key(old, new, key):
    with pytest.raises(ListError) as refused:
        good_clients(HOSTED_LIST.replace(old, new).encode(), {}, ())
    [problem] = refused.value.problems
    assert problem.startswith(f"clients.client-b.{key}: ")
    assert new not in problem


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("change-manager-b.example.test", "public_names.change_manager"),
        ("web-b.example.test", "public_names.apps"),
    ],
)
def test_rule_18_a_name_this_servers_own_containers_call_is_never_a_clients(name, key):
    served_here = ("id.example.test", name)
    with pytest.raises(ListError) as refused:
        good_clients(HOSTED_LIST.encode(), {}, served_here)
    [problem] = refused.value.problems
    assert problem.startswith(f"clients.client-b.{key}: ")
    assert "SDS_LANDLORD_SERVED_HERE" in problem and name not in problem


def test_rule_18_a_server_and_a_github_app_are_shared_and_one_client_may_name_its_own_twice():
    twice = 'a-web-app = "appuuida1"\na-web-again = "appuuida1"'
    listed = HOSTED_LIST.replace('a-web-app = "appuuida1"', twice)
    assert set(good_clients(listed.encode(), {}, ())) == {"client-a", "client-b"}


@pytest.mark.parametrize(
    ("name", "client", "uuid"),
    [
        # Another client's app by its uuid, recorded as finished, for a client off the list too.
        ("made-earlier", "client-a", "appuuidb1"),
        ("made-earlier", "client-gone", "appuuidb1"),
        # A name the list gives, whether the create is finished or not.
        ("b-web-app", "client-a", "someuuid1"),
        ("b-web-app", "client-a", None),
    ],
)
def test_rule_18_the_list_and_the_created_records_are_counted_together(name, client, uuid):
    created = {name: created_record(client, DATABASE, uuid, 1, 1)}
    with pytest.raises(ListError) as refused:
        good_clients(HOSTED_LIST.encode(), created, ())
    [problem] = refused.value.problems
    assert problem.startswith("clients.client-b.apps.b-web-app: ")
    assert f"the landlord's record of {name}, for {client}" in problem


def test_rule_18_a_created_record_that_would_name_another_clients_app_isnt_written(creating, capfd):
    creating.hosting._create = lambda kind, new, *given: "appuuidb1"
    assert creating.ask(ASKS["app"][0], app_body()) == (503, b"")
    # The record is refused, and the list isn't called bad for it.
    [line] = log_lines(capfd.readouterr())
    assert line["reason"].startswith("a create can't be recorded: clients.client-b.apps.b-web-app")
    assert read_records(creating.launches.journal).whole["a-new-app"]["uuid"] is None
    deploy = {"resource": "a-new-app", "commit": COMMIT}
    assert creating.ask(DEPLOY_PATH, deploy)[0] == 403
    # The other client isn't held up by it.
    deploy = {"resource": "b-web-app", "commit": COMMIT}
    assert creating.ask(DEPLOY_PATH, deploy, client="client-b")[0] == 202


def test_rule_18_an_unfinished_create_is_never_finished_with_another_clients_app(creating):
    unfinished = created_record("client-a", APP, None, 1, 1)
    creating.launches.journal.write_created("a-new-app", unfinished)
    creating.hosting.app_named = lambda *given: "appuuidb1"
    assert creating.ask(ASKS["app"][0], app_body()) == (503, b"")
    assert read_records(creating.launches.journal).whole["a-new-app"] == unfinished
