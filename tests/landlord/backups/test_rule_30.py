"""Rule 30, the backup's part on the landlord: what Docker, Coolify, and R2 give back is checked
before it's used. A dump's output stream, a database's engine, or a bucket's list not of its
vendor's contract fails as `VendorFailed`, which the ask answers as couldn't check, and its text
never reaches a reason."""

import io
import struct
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.coolify import Coolify
from sds.landlord.docker import Docker
from sds.landlord.r2 import MOST_PAGES, R2
from sds.landlord.vendors import PastCap, StorageCredential, VendorFailed
from tests.landlord.backups.conftest import made_up_r2_credential
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound

MARKER = "zz-backup-marker"
# Entities that expand to 10^9 bytes: expat refuses them past its limits, so the list fails.
EXPANDING = (
    "<!DOCTYPE l [<!ENTITY e0 'aaaaaaaaaa'>"
    + "".join(f"<!ENTITY e{n} '{f'&e{n - 1};' * 10}'>" for n in range(1, 9))
    + "]><l>&e8;</l>"
).encode()


@pytest.mark.parametrize(
    "listed",
    [
        b"not xml " + MARKER.encode(),
        b"<Error><Message>" + MARKER.encode() + b"</Message></Error>",
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<Contents><Key></Key></Contents></ListBucketResult>",
        EXPANDING,
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<IsTruncated>true</IsTruncated></ListBucketResult>",
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<Contents><Key>a-database/one.dump</Key></Contents></ListBucketResult>",
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<IsTruncated>true</IsTruncated><NextContinuationToken></NextContinuationToken>"
        b"</ListBucketResult>",
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<IsTruncated>" + MARKER.encode() + b"</IsTruncated></ListBucketResult>",
    ],
)
def test_rule_30_a_list_r2_didnt_give_as_its_contract_fails(listed):
    key_id, secret = made_up_r2_credential()
    storage = R2(
        "made-up.r2.cloudflarestorage.com", outbound(FakeSender(Reply(200, listed))), now=_now
    )
    with pytest.raises(VendorFailed) as failed:
        storage.keys("sds-client-a", StorageCredential(key_id, SecretValue(secret)), "a-database/")
    assert MARKER not in str(failed.value)


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(200, {"uuid": "dbuuida1"}),
        json_reply(200, {"database_type": " "}),
        json_reply(200, {"database_type": 7}),
        json_reply(200, [MARKER]),
        json_reply(404, {"message": MARKER}),
    ],
)
def test_rule_30_an_engine_coolify_didnt_give_fails(reply):
    coolify = Coolify("coolify.example.test", Placed("made-up-token"), outbound(FakeSender(reply)))
    with pytest.raises(VendorFailed) as failed:
        coolify.database_engine("dbuuida1")
    assert MARKER not in str(failed.value)


@pytest.mark.parametrize(
    "stream",
    [
        struct.pack(">BxxxL", 1, 10) + b"short",
        struct.pack(">BxxxL", 1, 3)[:5],
    ],
)
def test_rule_30_a_dump_stream_that_ends_inside_a_frame_fails(docker_api, stream):
    docker_api.replies += [(201, b'{"Id": "abc123"}'), (200, stream)]
    with pytest.raises(VendorFailed):
        Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], io.BytesIO(), 30, 1024)


def test_rule_30_a_dump_with_no_exit_code_fails(docker_api):
    docker_api.replies += [
        (201, b'{"Id": "abc123"}'),
        (200, b""),
        (200, b'{"ExitCode": null, "Running": true}'),
    ]
    with pytest.raises(VendorFailed):
        Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], io.BytesIO(), 30, 1024)


def _now():
    return datetime(2026, 12, 15, 20, 0, tzinfo=UTC)


def test_rule_30_a_frame_declared_past_the_cap_is_refused_before_it_is_read(docker_api):
    docker_api.replies += [(201, b'{"Id": "abc123"}'), (200, struct.pack(">BxxxL", 1, 2**31))]
    with pytest.raises(PastCap):
        Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], io.BytesIO(), 30, 1024)


def test_rule_30_a_frame_of_a_stream_not_asked_for_fails(docker_api):
    docker_api.replies += [(201, b'{"Id": "abc123"}'), (200, struct.pack(">BxxxL", 0, 3) + b"in!")]
    with pytest.raises(VendorFailed, match="stream"):
        Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], io.BytesIO(), 30, 1024)


def test_rule_30_a_list_that_never_ends_fails_at_the_most_pages():
    key_id, secret = made_up_r2_credential()
    truncated = Reply(
        200,
        b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<IsTruncated>true</IsTruncated><NextContinuationToken>again</NextContinuationToken>"
        b"</ListBucketResult>",
    )
    sender = FakeSender(*[truncated] * (MOST_PAGES + 1))
    storage = R2("made-up.r2.cloudflarestorage.com", outbound(sender), now=_now)
    with pytest.raises(VendorFailed):
        storage.keys("sds-client-a", StorageCredential(key_id, SecretValue(secret)), "a-database/")
    assert len(sender.sent) == MOST_PAGES
