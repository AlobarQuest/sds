"""Rule 21: any ask can be made a second time without doing harm. Each of the three asks, asked
again, gives the same answer, and asks the vendor for the same thing again."""

import json

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_set import SET_PATH
from tests.landlord.conftest import COMMIT


def test_rule_21_a_token_asked_for_again_is_a_new_token_for_the_same_repository(landlord):
    first = landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    second = landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    assert (first[0], second[0]) == (200, 200)
    assert json.loads(first[1])["repository"] == json.loads(second[1])["repository"]
    assert landlord.tokens.asked[0] == landlord.tokens.asked[1]


def test_rule_21_a_deploy_asked_for_again_is_started_again_at_the_same_commit(landlord):
    ask = {"resource": "a-web-app", "commit": COMMIT}
    first, second = landlord.ask(DEPLOY_PATH, ask), landlord.ask(DEPLOY_PATH, ask)
    assert first == second
    assert first[0] == 202
    assert landlord.hosting.deployed == [("appuuida1", COMMIT)] * 2


def test_rule_21_a_set_asked_for_again_is_set_again_and_the_last_set_stands(landlord):
    ask = {"resource": "a-web-app", "name": "MADE_UP", "value": "one"}
    first, second = landlord.ask(SET_PATH, ask), landlord.ask(SET_PATH, ask)
    assert first == second
    assert first[0] == 200
    assert landlord.ask(SET_PATH, ask | {"value": "two"})[0] == 200
    assert landlord.hosting.variables[-1] == ("appuuida1", "MADE_UP", "two")
