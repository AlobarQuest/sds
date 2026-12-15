"""The three asks' good paths, over a real local socket, each reply read by the instance's own
caller's contract, so the landlord answers what the caller reads as a token, started, or set."""

import json

from sds.identity_and_secrets.landlord import EXPIRES_AT, GITHUB_TOKEN_PATH, REPOSITORY, TOKEN
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH, Deploy, deploy_answer_from
from sds.identity_and_secrets.landlord_replies import zoned_time
from sds.identity_and_secrets.landlord_set import SET_PATH, SetVariable, set_answer_from
from tests.landlord.conftest import COMMIT, EXPIRES


def test_a_github_token_is_given_for_the_one_repository_the_name_stands_for(landlord):
    status, body = landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    assert status == 200
    reply = json.loads(body)
    assert set(reply) == {TOKEN, REPOSITORY, EXPIRES_AT}
    assert reply[TOKEN] == landlord.tokens.token
    assert reply[REPOSITORY] == "made-up-owner/a-web"
    assert zoned_time(reply[EXPIRES_AT]) == EXPIRES
    assert [r.full_name for r in landlord.tokens.asked] == ["made-up-owner/a-web"]
    assert [r.installation for r in landlord.tokens.asked] == [101]


def test_a_deploy_is_started_for_the_app_the_name_stands_for_and_echoes_the_ask(landlord):
    status, body = landlord.ask(DEPLOY_PATH, {"resource": "a-web-app", "commit": COMMIT})
    assert status == 202
    answer = deploy_answer_from(status, body, "a-web-app", COMMIT)
    assert answer.answer is Deploy.STARTED
    assert landlord.hosting.deployed == [("appuuida1", COMMIT)]


def test_a_variable_is_set_on_the_app_the_name_stands_for_and_its_value_isnt_echoed(landlord):
    ask = {"resource": "a-web-app", "name": "MADE_UP_SETTING", "value": "made-up value"}
    status, body = landlord.ask(SET_PATH, ask)
    assert status == 200
    assert set_answer_from(status, body, "a-web-app", "MADE_UP_SETTING").answer is SetVariable.SET
    assert b"made-up value" not in body
    assert landlord.hosting.variables == [("appuuida1", "MADE_UP_SETTING", "made-up value")]


def test_each_client_is_served_from_its_own_list(landlord):
    status, _ = landlord.ask(
        DEPLOY_PATH, {"resource": "b-web-app", "commit": COMMIT}, client="client-b"
    )
    assert status == 202
    assert landlord.hosting.deployed == [("appuuidb1", COMMIT)]
