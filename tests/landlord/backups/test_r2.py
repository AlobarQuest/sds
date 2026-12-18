"""The R2 adapter: each request signed with AWS Signature Version 4 in its query, sent through the
outbound guard with no Authorization header, to the one bucket and key asked. Its sender is a fake,
so nothing reaches R2."""

import base64
import hashlib
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlsplit

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.r2 import R2, presigned
from sds.landlord.vendors import StorageCredential, VendorFailed
from tests.landlord.backups.conftest import made_up_r2_credential
from tests.landlord.conftest import FakeSender, outbound

HOST = "made-up-account.r2.cloudflarestorage.com"
NOW = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
KEY = "a-database/20261215T200000Z.made-up-backup.dump"
LISTED = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
    b"<Name>sds-client-a</Name><Prefix>a-database/</Prefix><IsTruncated>false</IsTruncated>"
    b"<Contents><Key>a-database/one.dump</Key><Size>3</Size></Contents>"
    b"<Contents><Key>a-database/two.dump</Key><Size>3</Size></Contents>"
    b"</ListBucketResult>"
)


@pytest.fixture
def credential():
    key_id, secret = made_up_r2_credential()
    return StorageCredential(key_id, SecretValue(secret))


def r2(sender):
    return R2(HOST, outbound(sender), now=lambda: NOW)


def test_the_signature_is_awss_own_example():
    """AWS's documented presigned GET (S3's "Authenticating Requests: Using Query Parameters"),
    with its example key, which is AWS's published example and no one's credential."""
    example = StorageCredential(
        "AKIA" + "IOSFODNN7EXAMPLE", SecretValue("wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY")
    )
    query = presigned(
        "GET",
        "examplebucket.s3.amazonaws.com",
        "/test.txt",
        (),
        {},
        example,
        datetime(2013, 5, 24, tzinfo=UTC),
        region="us-east-1",
        expires=86400,
    )
    assert dict(query)["X-Amz-Signature"] == (
        "aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404"
    )


def test_a_put_is_signed_in_its_query_with_its_checksum_and_no_authorization(credential):
    sender = FakeSender(Reply(200, b""))
    r2(sender).put("sds-client-a", credential, KEY, b"made-up dump")
    [sent] = sender.sent
    url = urlsplit(sent.url)
    query = dict(parse_qsl(url.query))
    assert (sent.method, url.netloc, url.path) == ("PUT", HOST, f"/sds-client-a/{KEY}")
    assert "Authorization" not in sent.headers
    assert sent.body == b"made-up dump"
    checksum = base64.b64encode(hashlib.sha256(b"made-up dump").digest()).decode()
    assert sent.headers["x-amz-checksum-sha256"] == checksum
    assert query["X-Amz-SignedHeaders"] == "host;x-amz-checksum-sha256"
    assert query["X-Amz-Credential"] == f"{credential.key_id}/20261215/auto/s3/aws4_request"
    assert credential.secret.reveal() not in sent.url + str(sent.headers)


def test_keys_are_read_from_the_list_for_the_prefix_asked(credential):
    sender = FakeSender(Reply(200, LISTED))
    keys = r2(sender).keys("sds-client-a", credential, "a-database/")
    assert keys == ["a-database/one.dump", "a-database/two.dump"]
    [sent] = sender.sent
    url = urlsplit(sent.url)
    assert (sent.method, url.path) == ("GET", "/sds-client-a")
    assert dict(parse_qsl(url.query))["prefix"] == "a-database/"
    assert dict(parse_qsl(url.query))["list-type"] == "2"


def a_page(keys, next_token=None):
    """One page of a `ListBucketResult` with `keys`, truncated when `next_token` is given."""
    contents = b"".join(b"<Contents><Key>" + key.encode() + b"</Key></Contents>" for key in keys)
    more = (
        b"<IsTruncated>true</IsTruncated><NextContinuationToken>"
        + next_token.encode()
        + b"</NextContinuationToken>"
        if next_token
        else b"<IsTruncated>false</IsTruncated>"
    )
    return Reply(
        200,
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        + more
        + contents
        + b"</ListBucketResult>",
    )


def test_keys_are_read_through_every_page_of_the_list(credential):
    sender = FakeSender(
        a_page(["a-database/one.dump"], "made-up/token+1"),
        a_page(["a-database/two.dump"], "made-up-token-2"),
        a_page(["a-database/three.dump"]),
    )
    keys = r2(sender).keys("sds-client-a", credential, "a-database/")
    assert keys == ["a-database/one.dump", "a-database/two.dump", "a-database/three.dump"]
    tokens = [
        dict(parse_qsl(urlsplit(sent.url).query)).get("continuation-token") for sent in sender.sent
    ]
    assert tokens == [None, "made-up/token+1", "made-up-token-2"]


def test_a_delete_reaches_the_one_key(credential):
    sender = FakeSender(Reply(204, b""))
    r2(sender).delete("sds-client-a", credential, KEY)
    [sent] = sender.sent
    assert (sent.method, urlsplit(sent.url).path) == ("DELETE", f"/sds-client-a/{KEY}")


@pytest.mark.parametrize(
    "call, reply",
    [
        ("put", Reply(403, b"<Error>made-up</Error>")),
        ("delete", Reply(200, b"")),
        ("keys", Reply(500, b"")),
    ],
)
def test_an_answer_not_expected_fails_without_rs_text(credential, call, reply):
    arguments = {"put": (KEY, b"x"), "delete": (KEY,), "keys": ("a-database/",)}[call]
    with pytest.raises(VendorFailed) as failed:
        getattr(r2(FakeSender(reply)), call)("sds-client-a", credential, *arguments)
    assert "made-up" not in str(failed.value)


def test_no_answer_fails_naming_its_type_alone(credential):
    with pytest.raises(VendorFailed, match="R2 gave no answer: NoAnswer"):
        r2(FakeSender(OSError("made-up text"))).put("sds-client-a", credential, KEY, b"x")
