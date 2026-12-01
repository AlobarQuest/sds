"""Rule 13, the Bitwarden store's part: the module that needs the credential holds it.

The access token is held by the store alone, and goes only into the SDK's login. No read, answer,
or `repr` holds it, so nothing the store gives a caller, a model included, holds it.
"""

from sds.identity_and_secrets.store import read


def test_rule_13_the_token_goes_only_into_the_sdks_login(made):
    made.holds("database_password")
    store = made.store()
    read(store, made.client, "database_password")
    read(store, made.client, "api_key")
    logins = [call for call in made.sdk.calls if call[0] == "login"]
    assert logins == [("login", (made.token.reveal(),), {})]
    others = [call for call in made.sdk.calls if call[0] != "login"]
    assert others
    assert not any(made.token.reveal() in repr(call) for call in others)


def test_rule_13_nothing_the_store_gives_out_holds_the_token(made):
    made.holds("database_password")
    store = made.store()
    answers = [read(store, made.client, name) for name in ("database_password", "api_key")]
    given = [repr(store), str(store), *(repr(answer) for answer in answers)]
    given += [answer.value.reveal() for answer in answers if answer.value is not None]
    assert not any(made.token.reveal() in text for text in given)
    assert not any(str(made.token.fingerprint) in text for text in given)
