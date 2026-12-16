"""Who is asking (D-126): the landlord knows a client by the SHA-256 of its credential. A missing,
unknown, or malformed credential is a 401 with no detail, and no vendor is asked."""

import json

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.credentials import hash_of, who_is_asking
from tests.landlord.conftest import made_up_credential

ASK = {"resource": "a-web"}


@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Basic made-up",
        "bearer {known}",
        "Bearer {known}x",
        "Bearer {unknown}",
        "Bearer sdsl_short",
    ],
)
def test_a_missing_unknown_or_malformed_credential_is_401_with_no_detail(landlord, authorization):
    known, unknown = landlord.credentials["client-a"], made_up_credential()
    headers = {} if authorization is None else {"Authorization": authorization.format(**locals())}
    status, body = landlord.ask(GITHUB_TOKEN_PATH, ASK, credential="", headers=headers)
    assert (status, body) == (401, b"")
    assert landlord.tokens.asked == []


def test_the_credential_is_checked_before_the_body(landlord):
    assert landlord.ask(GITHUB_TOKEN_PATH, b"not json", credential=made_up_credential())[0] == 401


def test_a_known_credential_is_its_client():
    a, b = made_up_credential(), made_up_credential()
    hashes = {"client-a": hash_of(a), "client-b": hash_of(b)}
    assert who_is_asking(f"Bearer {b}", hashes) == "client-b"
    assert who_is_asking(f"Bearer {made_up_credential()}", hashes) is None


def test_the_hash_is_sha256_in_hex_and_never_the_credential():
    credential = made_up_credential()
    assert len(hash_of(credential)) == 64
    assert credential not in hash_of(credential)


@pytest.mark.parametrize(
    "hashes",
    [
        "not json",
        "[]",
        '{"client-a": 7}',
        '{"client-a": "short"}',
        json.dumps({"client-a": "a" * 64, "client-b": "a" * 64}),
    ],
)
def test_a_hashes_file_that_cant_be_read_is_503(landlord, hashes):
    landlord.paths["hashes"].write_text(hashes)
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK) == (503, b"")


def test_a_missing_hashes_file_is_503(landlord):
    landlord.paths["hashes"].unlink()
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK) == (503, b"")
