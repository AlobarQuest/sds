"""Rule 30, for a role's password: an ask that isn't exactly the contract's is malformed, so nothing
given can end the statement it goes in, and nothing is run."""

import pytest

from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH
from tests.landlord.role_password.conftest import RECORD, VERIFIER


@pytest.mark.parametrize(
    "verifier",
    [
        "a-plain-password",
        "",
        None,
        7,
        VERIFIER + "'; DROP ROLE x; --",
        VERIFIER + "\n",
        VERIFIER.replace("4096", "1"),
        "md5" + "0" * 32,
    ],
)
def test_rule_30_only_a_verifier_is_taken(database, verifier):
    assert database.ask(verifier=verifier)[0] == 400
    assert database.docker.executed == []


@pytest.mark.parametrize("body", [b"[]", b"zz", {"resource": RECORD}, {"verifier": VERIFIER}])
def test_rule_30_a_body_without_its_two_keys_is_malformed(database, body):
    assert database.landlord.ask(ROLE_PASSWORD_PATH, body)[0] == 400
