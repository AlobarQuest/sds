"""Rule 25, the Bitwarden store's part: it reads only the IDs its map names, and only reads.

The store makes two calls to the SDK, the login and the read of one secret by ID, and the real
SDK is sent nothing else.
"""

import uuid

from bitwarden_sdk import BitwardenClient

from sds.identity_and_secrets.store import Read, read
from sds.modules.bitwarden.sdk import real_sdk


def test_rule_25_a_read_asks_only_for_the_id_the_map_names(made):
    asked = made.holds("database_password")
    read(made.store(), made.client, "database_password")
    assert [call[0] for call in made.sdk.calls] == ["login", "get"]
    assert made.sdk.calls[1] == ("get", (asked,), {})


def test_rule_25_a_name_the_map_doesnt_hold_asks_bitwarden_nothing(made):
    answer = read(made.store(), made.client, "unmapped_name")
    assert answer.answer is Read.NOT_THERE
    assert made.built_for == []
    assert made.sdk.calls == []


def test_rule_25_the_real_sdk_is_sent_only_the_login_and_one_read(monkeypatch):
    sent = []

    def run_command(_client, command):
        sent.append(command.to_dict())
        return {"success": True, "data": None}

    monkeypatch.setattr(BitwardenClient, "_run_command", run_command)
    token = f"made-up-token-{uuid.uuid4().hex}"
    secret_id = str(uuid.uuid4())
    sdk = real_sdk("https://api.made-up.example", "https://identity.made-up.example")
    sdk.login(token)
    sdk.get(secret_id)
    assert sent == [
        {"loginAccessToken": {"accessToken": token}},
        {"secrets": {"get": {"id": secret_id}}},
    ]
