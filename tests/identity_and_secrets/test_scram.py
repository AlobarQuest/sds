"""A password's verifier, as PostgreSQL keeps it."""

import base64
import hashlib
import hmac

import pytest

from sds.identity_and_secrets.scram import is_a_verifier, verifier_for
from sds.identity_and_secrets.values import SecretValue

# RFC 7677's own example: its password and salt, what the two sides said, and what each proved.
PASSWORD = SecretValue("pencil")
SALT = base64.b64decode("W22ZaJ0SNY7soEsUEjb6gQ==")
NONCE = "rOprNGfwEbeRWgbNEkqO%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0"
SAID = (
    f"n=user,r=rOprNGfwEbeRWgbNEkqO,r={NONCE},s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096,c=biws,r={NONCE}"
).encode()
CLIENTS_PROOF = base64.b64decode("dHzbZapWIk4jUhN+Ute9ytag9zjfMHgsqmmiz7AndVQ=")
SERVERS_PROOF = base64.b64decode("6rriTRBi23WpRR/wtup+mMhUZUn/dB5nLTJRsjl95G4=")


def test_a_verifier_proves_the_standards_own_example():
    keys = verifier_for(PASSWORD, SALT).reveal().split("$")[2]
    stored, server = (base64.b64decode(each) for each in keys.split(":"))

    assert hmac.digest(server, SAID, "sha256") == SERVERS_PROOF
    signed = hmac.digest(stored, SAID, "sha256")
    clients_key = bytes(a ^ b for a, b in zip(CLIENTS_PROOF, signed, strict=True))
    assert hashlib.sha256(clients_key).digest() == stored


def test_two_verifiers_of_one_password_are_on_different_salts():
    first, second = verifier_for(PASSWORD), verifier_for(PASSWORD)

    assert is_a_verifier(first.reveal()) and is_a_verifier(second.reveal())
    assert first != second


@pytest.mark.parametrize("password", ["two words", "caf\u00e9", "line\nend"])
def test_a_password_the_database_would_change_is_refused_and_not_repeated(password):
    with pytest.raises(ValueError) as refusal:
        verifier_for(SecretValue(password))

    assert password not in str(refusal.value)


VERIFIER = verifier_for(PASSWORD, SALT).reveal()


@pytest.mark.parametrize(
    "text",
    [
        "pencil",
        VERIFIER + "'",
        VERIFIER + "\n",
        VERIFIER.replace("4096", "1"),
        VERIFIER.replace("SHA-256", "SHA-1"),
        None,
    ],
)
def test_anything_else_isnt_a_verifier(text):
    assert not is_a_verifier(text)
