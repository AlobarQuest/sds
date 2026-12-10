"""Rule 30, the Bitwarden store's part: every reply is checked before it's used.

A read's reply is used only when it's the SDK's documented shape, it's for the ID asked for, it's
in the client's organization and project, and its value isn't empty. The project's cases are in
`test_store.py`. A login's reply is used only when it
says the login worked. Anything else couldn't check, and is never read as not there.
"""

import dataclasses
import uuid

import pytest
from bitwarden_sdk import (
    AccessTokenLoginResponse,
    ResponseForAccessTokenLoginResponse,
    ResponseForSecretResponse,
)

from sds.identity_and_secrets.store import Read, read


def _changed(reply, **fields):
    return ResponseForSecretResponse(True, dataclasses.replace(reply.data, **fields))


def _replies(made, asked):
    good = made.secret(asked, made.organization_id, made.project_id)
    return {
        "another secret": made.secret(made.an_id(), made.organization_id, made.project_id),
        "another organization": made.secret(asked, made.an_id(), made.project_id),
        "an empty value": _changed(good, value=""),
        "a value with space around it": _changed(good, value=" made-up-value "),
        "a value that isn't text": _changed(good, value=7),
        "an ID that isn't a UUID": _changed(good, id=asked),
        "an organization that isn't a UUID": _changed(good, organization_id=made.organization_id),
        "no data": ResponseForSecretResponse(True, None),
        "not a success": ResponseForSecretResponse(False, good.data),
        "another shape": {"success": True, "data": {"id": asked, "value": "made-up-value"}},
        "nothing": None,
    }


@pytest.mark.parametrize(
    "case",
    [
        "another secret",
        "another organization",
        "an empty value",
        "a value with space around it",
        "a value that isn't text",
        "an ID that isn't a UUID",
        "an organization that isn't a UUID",
        "no data",
        "not a success",
        "another shape",
        "nothing",
    ],
)
def test_rule_30_a_read_reply_that_doesnt_check_out_couldnt_check(made, case):
    asked = made.ids["database_password"]
    made.sdk.replies[asked] = _replies(made, asked)[case]
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason


@pytest.mark.parametrize(
    "reply",
    [
        ResponseForAccessTokenLoginResponse(True, AccessTokenLoginResponse(False, False, False)),
        ResponseForAccessTokenLoginResponse(True, None),
        ResponseForAccessTokenLoginResponse(False, AccessTokenLoginResponse(True, False, False)),
        {"success": True, "data": {"authenticated": True}},
        None,
    ],
)
def test_rule_30_a_login_reply_that_isnt_a_login_couldnt_check_and_nothing_is_read(made, reply):
    made.holds("database_password")
    made.sdk.login_reply = reply
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert [call[0] for call in made.sdk.calls] == ["login"]


@pytest.mark.parametrize(
    "error",
    [
        Exception("Received error message from server: [404 Not Found] <html>made-up</html>"),
        Exception('Received error message from server: [404 Not Found] {"message": "other"}'),
        Exception("Received error message from server: [500 Internal Server Error] {}"),
        Exception("made-up network failure"),
        AssertionError(),
        ValueError("badly formed hexadecimal UUID string"),
    ],
)
def test_rule_30_only_bitwardens_own_404_is_not_there(made, error):
    made.sdk.replies[made.ids["database_password"]] = error
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK


def test_rule_30_bitwardens_404_for_the_id_is_not_there(made):
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.NOT_THERE
    assert [call[0] for call in made.sdk.calls] == ["login", "get"]
    assert uuid.UUID(made.sdk.calls[1][1][0])


def test_rule_30_a_404_whose_json_names_a_key_twice_isnt_bitwardens_404(made):
    made.sdk.replies[made.ids["database_password"]] = Exception(
        "Received error message from server: [404 Not Found] "
        '{"message": "Resource not found.", "message": "Resource not found."}'
    )
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
