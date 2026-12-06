"""The shape of a UUID that the Bitwarden ID setting kind and the modules check: lowercase hex in
groups of 8, 4, 4, 4, and 12."""

import uuid

import pytest

from sds.identity_and_secrets.uuids import UUID_HEX


def test_a_uuid_in_lowercase_hex_matches():
    assert UUID_HEX.fullmatch(str(uuid.uuid4())) is not None


@pytest.mark.parametrize(
    "made",
    [
        lambda: str(uuid.uuid4()).upper(),
        lambda: uuid.uuid4().hex,
        lambda: "{" + str(uuid.uuid4()) + "}",
        lambda: "urn:uuid:" + str(uuid.uuid4()),
        lambda: str(uuid.uuid4())[:-1],
        lambda: str(uuid.uuid4()) + "0",
        lambda: str(uuid.uuid4()) + "\n",
        lambda: str(uuid.uuid4()).replace("-", "_"),
        lambda: "g" + str(uuid.uuid4())[1:],
        lambda: "",
    ],
)
def test_anything_else_doesnt_match(made):
    assert UUID_HEX.fullmatch(made()) is None
