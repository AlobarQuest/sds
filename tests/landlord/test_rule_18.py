"""Rule 18: the landlord does its short list of things for an instance only for that instance's
own client. A name not on the asking client's list is refused with the one refusal, on the
landlord's own list, and no vendor is asked."""

import json

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_replies import is_the_refusal
from sds.identity_and_secrets.landlord_set import SET_PATH
from tests.landlord.conftest import COMMIT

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
