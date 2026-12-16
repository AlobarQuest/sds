"""Rule 18: the landlord does its short list of things for an instance only for that instance's
own client. A name not on the asking client's list, or a launch the landlord didn't create for the
asking client, is refused with the one refusal, on the landlord's own list and labels, and no vendor
is asked."""

import json

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch import REMOVE_PATH, START_PATH
from sds.identity_and_secrets.landlord_launch_read import READ_PATH
from sds.identity_and_secrets.landlord_launch_run import CLOSE_PATH, RUN_PATH
from sds.identity_and_secrets.landlord_launch_write import WRITE_PATH, WriteAsk
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_replies import is_the_refusal
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.modules.github.branch_writer import Written
from tests.landlord.conftest import COMMIT, start_body, started

ASKS = {
    GITHUB_TOKEN_PATH: lambda name: {"resource": name},
    DEPLOY_PATH: lambda name: {"resource": name, "commit": COMMIT},
    SET_PATH: lambda name: {"resource": name, "name": "MADE_UP", "value": "x"},
}
# Another client's name, a name on no list, and a name of the other kind on the client's own list.
NOT_ON_THE_LIST = {
    GITHUB_TOKEN_PATH: ["b-web", "no-such-name", "a-web-app"],
    DEPLOY_PATH: ["b-web-app", "no-such-name", "a-web"],
    SET_PATH: ["b-web-app", "no-such-name", "a-web"],
}


def nothing_asked(landlord):
    return (landlord.tokens.asked, landlord.hosting.deployed, landlord.hosting.variables) == (
        [],
        [],
        [],
    )


@pytest.mark.parametrize(
    ("path", "name"), [(path, name) for path, names in NOT_ON_THE_LIST.items() for name in names]
)
def test_rule_18_a_name_not_on_the_asking_clients_list_is_refused(landlord, path, name):
    status, body = landlord.ask(path, ASKS[path](name))
    assert status == 403
    assert is_the_refusal(body)
    assert json.loads(body) == {"refused": "not_on_the_list"}
    assert nothing_asked(landlord)


def test_rule_18_the_list_is_read_at_each_ask_so_a_name_taken_off_it_is_refused(landlord):
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})[0] == 200
    landlord.paths["clients"].write_text("[clients.client-a]\n")
    status, body = landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    assert (status, is_the_refusal(body)) == (403, True)


def test_rule_18_what_the_ask_claims_about_its_client_is_never_read(landlord):
    claimed = {"resource": "b-web", "client": "client-b"}
    status, _ = landlord.ask(GITHUB_TOKEN_PATH, claimed)
    assert status == 400
    assert nothing_asked(landlord)


LAUNCH_ASKS = {
    RUN_PATH: lambda launch: {"launch": launch, "step": 1, "command": ["x"], "time_limit_s": 1},
    WRITE_PATH: lambda launch: WriteAsk(launch, 1, (Written("a", b"a", "100644"),)).body(),
    CLOSE_PATH: lambda launch: {"launch": launch},
    READ_PATH: lambda launch: {"launch": launch},
    REMOVE_PATH: lambda launch: {"launch": launch},
}


@pytest.mark.parametrize("path", sorted(LAUNCH_ASKS))
def test_rule_18_another_clients_launch_or_a_name_it_never_made_is_refused(landlord, path):
    launch = started(landlord)
    docker = landlord.launches.docker
    for name in (launch, "launch-" + "0" * 32, "a-web-app"):
        status, body = landlord.ask(path, LAUNCH_ASKS[path](name), client="client-b")
        assert (status, is_the_refusal(body)) == (403, True)
    assert docker.executed == [] and docker.containers_[launch].networks == [launch]
    assert landlord.ask(REMOVE_PATH, {"launch": launch})[0] == 200


def test_rule_18_a_start_from_a_repository_not_on_the_clients_list_is_refused(landlord):
    status, body = landlord.ask(START_PATH, start_body(repository="b-web"))
    assert (status, is_the_refusal(body)) == (403, True)
    assert landlord.launches.docker.containers_ == {}


def test_rule_18_the_same_names_asked_by_another_client_are_another_launch(landlord):
    launch = started(landlord)
    status, body = landlord.ask(START_PATH, start_body(repository="b-web"), client="client-b")
    assert status == 200
    assert json.loads(body)["launch"] != launch


def test_rule_18_a_secret_is_placed_only_in_the_asking_clients_own_app(landlord):
    body = {"resource": "b-web-app", "name": "made-up-secret", "value": "made-up-value"}
    status, reply = landlord.ask(PLACE_PATH, body)
    assert (status, is_the_refusal(reply)) == (403, True)
    assert landlord.launches.docker.put == []
