"""Rule 23, the Bitwarden store's part: a secret goes from Bitwarden to what uses it, never
into a log or a message.

The value comes back as a `SecretValue`, which never shows. The token, and the SDK's text, which
can hold what was sent, never reach an answer's reason, an exception's text, or a log.
"""

import logging

import pytest

from sds.identity_and_secrets.store import Read, read


def test_rule_23_the_value_comes_back_as_a_secret_value_that_never_shows(made):
    made.holds("database_password", "made-up-value-that-never-shows")
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.THE_VALUE
    assert answer.value is not None
    assert answer.value.reveal() == "made-up-value-that-never-shows"
    assert "made-up-value-that-never-shows" not in repr(answer)


@pytest.mark.parametrize("call", ["login", "get"])
def test_rule_23_the_sdks_text_never_reaches_a_reason(made, call):
    leaked = f"the server echoed {made.token.reveal()} and a made-up-value"
    if call == "login":
        made.sdk.login_reply = Exception(leaked)
    else:
        made.sdk.replies[made.ids["database_password"]] = Exception(leaked)
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert made.token.reveal() not in answer.reason
    assert "echoed" not in answer.reason
    assert "made-up-value" not in answer.reason


def test_rule_23_a_refused_part_is_named_and_its_value_never_repeated(made):
    for part, given in [
        ("organization_id", "NOT-A-UUID-made-up-text"),
        ("api_url", "http://made-up-text.example"),
        ("identity_url", "https://made-up-user:made-up-text@identity.example"),
        ("ids", {"database_password": "made-up-text-not-an-id"}),
    ]:
        with pytest.raises(ValueError) as refused:
            made.store(**{part: given})
        assert "made-up-text" not in str(refused.value)


def test_rule_23_the_store_logs_nothing(made, caplog):
    caplog.set_level(logging.DEBUG)
    made.holds("database_password")
    made.sdk.replies[made.ids["api_key"]] = Exception(made.token.reveal())
    store = made.store()
    read(store, made.client, "database_password")
    read(store, made.client, "api_key")
    assert caplog.records == []
