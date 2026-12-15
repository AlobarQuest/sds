"""Rule 23, the Bitwarden store's part: a secret goes from Bitwarden to what uses it, never
into a log or a message.

The value comes back as a `SecretValue`, which never shows. The token, and the SDK's text, which
can hold what was sent, never reach an answer's reason, an exception's text, or a log.
"""

import logging
import subprocess
import sys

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
        ("project_id", "NOT-A-UUID-made-up-text"),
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


# Run in a new process, so that the SDK's bridge from its logs to Python's starts with every
# level on. The token is made-up and built here; the address is one nothing listens on.
REAL_SDK_LOGIN = """
import base64, logging, secrets, sys, uuid
from sds.modules.bitwarden.sdk import real_sdk
records = []
handler = logging.Handler()
handler.emit = lambda record: records.append(record.getMessage())
logging.getLogger().setLevel(1)
logging.getLogger().addHandler(handler)
client_secret = "madeupsecret" + secrets.token_hex(8)
key = base64.b64encode(secrets.token_bytes(16)).decode()
token = ".".join(["0", str(uuid.uuid4()), client_secret]) + ":" + key
sdk = real_sdk("https://127.0.0.1:9/api", "https://127.0.0.1:9/identity")
try:
    sdk.login(token)
except Exception as error:
    reached = "127.0.0.1:9" in str(error)
else:
    sys.exit("the login worked against an address nothing listens on")
print(reached, any(client_secret in record or key in record for record in records), len(records))
"""


def test_rule_23_the_real_sdk_logs_no_part_of_the_token_and_goes_only_to_its_address():
    ran = subprocess.run(
        [sys.executable, "-c", REAL_SDK_LOGIN], capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == 0, ran.stderr[-500:]
    reached, leaked, _records = ran.stdout.split()
    assert reached == "True"
    assert leaked == "False"


def test_rule_23_no_attribute_of_the_account_holds_the_token_after_a_login(made):
    made.holds("database_password")
    store = made.store()
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
    account = store._account
    held = {name: getattr(account, name) for name in type(account).__slots__}
    # The session is Bitwarden's SDK, which keeps its own login; the fake keeps each call made.
    # The SDK's factory is the test's, which holds the made-up token to check against.
    assert held.pop("_session") is made.sdk
    assert held.pop("_sdk") == made.factory
    assert held["_token"] is made.source
    for name, value in held.items():
        assert made.token.reveal() not in repr(value), name
        assert value != made.token, name
