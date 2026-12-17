"""The buckets file: each client's own bucket and credential, read whole at each ask. A file of
another shape, or one that gives a bucket or a credential to two clients, can't be read."""

import pytest

from sds.landlord.backup_settings import Bucket, read_buckets, read_storage_credential
from sds.landlord.clients import ListError
from tests.landlord.backups.conftest import made_up_r2_credential, place

GOOD = """
[clients.client-a]
bucket = "sds-client-a"
credential = "/made-up/r2-client-a"

[clients.client-b]
bucket = "sds-client-b"
credential = "/made-up/r2-client-b"
"""


def test_each_clients_bucket_is_read(tmp_path):
    path = tmp_path / "buckets.toml"
    path.write_text(GOOD)
    buckets = read_buckets(path)
    assert buckets["client-a"].name == "sds-client-a"
    assert str(buckets["client-b"].credential) == "/made-up/r2-client-b"


@pytest.mark.parametrize(
    "text",
    [
        GOOD.replace("sds-client-b", "sds-client-a"),
        GOOD.replace("r2-client-b", "r2-client-a"),
        GOOD.replace('"/made-up/r2-client-a"', '"r2-client-a"'),
        GOOD.replace("sds-client-a", "SDS_Client_A"),
        GOOD.replace("sds-client-a", "ab"),
        GOOD.replace("[clients.client-a]", "[clients.Client-A]"),
        GOOD + 'region = "made-up"\n',
        "[other]\n",
        "not toml [",
    ],
)
def test_a_file_of_another_shape_cant_be_read(tmp_path, text):
    path = tmp_path / "buckets.toml"
    path.write_text(text)
    with pytest.raises(ListError):
        read_buckets(path)


def test_a_file_not_there_cant_be_read(tmp_path):
    with pytest.raises(ListError):
        read_buckets(tmp_path / "none.toml")


def test_a_placed_credential_is_read_as_its_key_id_and_its_secret(tmp_path):
    key_id, secret = made_up_r2_credential()
    place(tmp_path / "r2", f"{key_id}:{secret}")
    credential = read_storage_credential(Bucket("sds-client-a", tmp_path / "r2"))
    assert not isinstance(credential, str)
    assert (credential.key_id, credential.secret.reveal()) == (key_id, secret)
    assert secret not in repr(credential)


def test_a_credential_not_placed_is_a_reason_that_names_it(tmp_path):
    reason = read_storage_credential(Bucket("sds-client-a", tmp_path / "r2"))
    assert reason == "the client's R2 credential isn't there"
