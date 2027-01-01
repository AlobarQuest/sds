"""The R2 adapter: a client's bucket in Cloudflare R2, through R2's S3-compatible API, with that
client's own credential (D-171), at the host the landlord's settings give
(`<account id>.r2.cloudflarestorage.com`), a bucket's path first.

Each request is signed with AWS Signature Version 4 in its query, a presigned request, by
`presigned`, the standard library's `hmac` and `hashlib` alone: the outbound guard sends it with no
credential of its own, so no Authorization header. The credential's secret never leaves the
landlord: only a signature does, which is good for that one method, path, query, and signed
headers, for `EXPIRES` seconds. The body isn't signed (`UNSIGNED-PAYLOAD`); its SHA-256 is sent in
the signed `x-amz-checksum-sha256` header, so R2 refuses a body that doesn't match it.

- A put: `PUT /<bucket>/<key>`, answered `200`. The guard never sends it twice. A body from a file
  is read and sent a piece at a time.
- A small object: `GET /<bucket>/<key>`, answered `200`, refused past the caller's cap.
- A large one, whose size the caller knows: the same `GET` with a `Range` for each piece of it,
  each answered `206` with exactly the bytes asked, so it's never held whole. Whether it's the
  object that was put is the caller's to check, by its checksum.
- Keys: `GET /<bucket>?list-type=2&prefix=<prefix>`, answered `200` with a `ListBucketResult`:
  each `Contents`' `Key`, a page of at most 1,000, and its `IsTruncated`, which every page states.
  A page whose `IsTruncated` is `true` gives its
  `NextContinuationToken`, sent back as `continuation-token` for the next page, until a page's is
  `false`, at most `MOST_PAGES` pages.
- A delete: `DELETE /<bucket>/<key>`, answered `204`, also for a key that isn't there.

These are S3's documented API as R2 states it. The put and both reads have run against R2
(`docs/operations/proofs.md`). No proof shows the keys or the delete: not yet run against it.
Anything else raises `VendorFailed`, whose reason never holds R2's text, the credential, or the
body.
"""

import base64
import hashlib
import hmac
import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import IO, Final
from urllib.parse import quote
from xml.etree import ElementTree

from sds.identity_and_secrets.outbound import Body, FileBody, NoAnswer, Outbound, Refused
from sds.landlord.vendors import StorageCredential, VendorFailed

ALGORITHM: Final = "AWS4-HMAC-SHA256"
REGION: Final = "auto"
SERVICE: Final = "s3"
UNSIGNED: Final = "UNSIGNED-PAYLOAD"
# How long a signature is good for, in seconds, from when it's made.
EXPIRES: Final = 300
CHECKSUM: Final = "x-amz-checksum-sha256"
LIST: Final = "{http://s3.amazonaws.com/doc/2006-03-01/}"
# The longest an upload may take, in seconds, and every other call.
PUT_TIMEOUT: Final = 900.0
TIMEOUT: Final = 30.0
# The longest one piece of a large object may take, in seconds.
RANGE_TIMEOUT: Final = 120.0
HEADERS: Final = {"User-Agent": "sds-landlord/1"}
# The bytes of a large object asked for at once.
RANGE: Final = 8 * 1024 * 1024
# The least cap on a piece's reply, so an error's own body is read and its status is known.
LEAST_REPLY: Final = 16 * 1024
# The characters S3 sends unescaped in a query; every other is escaped.
UNRESERVED: Final = "-_.~"
SIGNED_PATH: Final = re.compile(r"(?:/[A-Za-z0-9._-]+)+")
# The most pages of a list read for one prefix: 100,000 keys.
MOST_PAGES: Final = 100


def presigned(
    method: str,
    host: str,
    path: str,
    params: Sequence[tuple[str, str]],
    headers: Mapping[str, str],
    credential: StorageCredential,
    now: datetime,
    region: str = REGION,
    expires: int = EXPIRES,
) -> list[tuple[str, str]]:
    """The query that signs one request: `params` and the signature's own, sorted, then the
    signature. `headers` are signed beside the host, each by its lowercase name. `path` holds no
    character a URL escapes, so it's signed as it's sent."""
    if SIGNED_PATH.fullmatch(path) is None:
        raise ValueError("a signed path is a bucket and a key of unescaped characters")
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    scope = f"{day}/{region}/{SERVICE}/aws4_request"
    signed = {"host": host, **{name.lower(): value.strip() for name, value in headers.items()}}
    names = ";".join(sorted(signed))
    query = sorted(
        [
            *params,
            ("X-Amz-Algorithm", ALGORITHM),
            ("X-Amz-Credential", f"{credential.key_id}/{scope}"),
            ("X-Amz-Date", stamp),
            ("X-Amz-Expires", str(expires)),
            ("X-Amz-SignedHeaders", names),
        ]
    )
    canonical = "\n".join(
        [
            method,
            path,
            "&".join(f"{_escaped(key)}={_escaped(value)}" for key, value in query),
            "".join(f"{name}:{signed[name]}\n" for name in sorted(signed)),
            names,
            UNSIGNED,
        ]
    )
    to_sign = "\n".join([ALGORITHM, stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = ("AWS4" + credential.secret.reveal()).encode()
    for part in (day, region, SERVICE, "aws4_request"):
        key = hmac.digest(key, part.encode(), "sha256")
    return [*query, ("X-Amz-Signature", hmac.new(key, to_sign.encode(), "sha256").hexdigest())]


def _escaped(text: str) -> str:
    return quote(text, safe=UNRESERVED)


class R2:
    def __init__(self, host: str, outbound: Outbound, now: Callable[[], datetime]) -> None:
        self._host = host
        self._outbound = outbound
        self._now = now

    def __repr__(self) -> str:
        return f"R2({self._host})"

    def put(self, bucket: str, credential: StorageCredential, key: str, body: Body) -> None:
        checksum = base64.b64encode(_sha256(body)).decode()
        signed = {CHECKSUM: checksum}
        headers = {"Content-Type": "application/octet-stream"} | signed
        path = f"/{bucket}/{key}"
        self._send("PUT", path, (), signed, credential, headers, body, 200, PUT_TIMEOUT)

    def get(self, bucket: str, credential: StorageCredential, key: str, most: int) -> bytes:
        path = f"/{bucket}/{key}"
        return self._send("GET", path, (), {}, credential, {}, None, 200, TIMEOUT, most)

    def get_into(
        self, bucket: str, credential: StorageCredential, key: str, size: int, into: IO[bytes]
    ) -> None:
        path = f"/{bucket}/{key}"
        for start in range(0, size, RANGE):
            length = min(RANGE, size - start)
            asked = {"Range": f"bytes={start}-{start + length - 1}"}
            cap = max(length, LEAST_REPLY)
            piece = self._send(
                "GET", path, (), {}, credential, asked, None, 206, RANGE_TIMEOUT, cap
            )
            if len(piece) != length:
                raise VendorFailed("R2 gave another number of bytes than were asked for")
            into.write(piece)

    def keys(self, bucket: str, credential: StorageCredential, prefix: str) -> list[str]:
        keys: list[str] = []
        first = (("list-type", "2"), ("prefix", prefix))
        params = first
        for _ in range(MOST_PAGES):
            listed = self._send("GET", f"/{bucket}", params, {}, credential, {}, None, 200, TIMEOUT)
            page, token = _keys(listed)
            keys += page
            if token is None:
                return keys
            params = (("continuation-token", token), *first)
        raise VendorFailed(f"R2's list ran past {MOST_PAGES} pages")

    def delete(self, bucket: str, credential: StorageCredential, key: str) -> None:
        path = f"/{bucket}/{key}"
        self._send("DELETE", path, (), {}, credential, {}, None, 204, TIMEOUT)

    def _send(
        self,
        method: str,
        path: str,
        params: Sequence[tuple[str, str]],
        signed: Mapping[str, str],
        credential: StorageCredential,
        headers: Mapping[str, str],
        body: Body | None,
        expected: int,
        timeout: float,
        largest_reply: int | None = None,
    ) -> bytes:
        """The reply's body, when R2 answers `expected`; otherwise `VendorFailed`."""
        try:
            query = presigned(method, self._host, path, params, signed, credential, self._now())
            reply = self._outbound.send(
                method,
                self._host,
                path,
                query=query,
                headers=HEADERS | dict(headers),
                permit=lambda m, h, p: (m, h, p) == (method, self._host, path),
                credential=None,
                body=body,
                timeout=timeout,
                largest_body=largest_reply,
            )
        except (Refused, NoAnswer, ValueError) as error:
            raise VendorFailed(f"R2 gave no answer: {type(error).__name__}") from None
        if reply.status != expected:
            raise VendorFailed(f"R2 answered {reply.status} to {method}, not {expected}")
        return reply.body


def _sha256(body: Body) -> bytes:
    if not isinstance(body, FileBody):
        return hashlib.sha256(body).digest()
    try:
        return body.sha256()
    except OSError as error:
        raise VendorFailed(f"the body's file can't be read: {type(error).__name__}") from None


def _keys(listed: bytes) -> tuple[list[str], str | None]:
    """Each key a page of a `ListBucketResult` gives, and its token for the next page, None when
    it's the last. Its parser, expat, refuses an entity that expands past its limits, and reads no
    external entity."""
    try:
        root = ElementTree.fromstring(listed)
    except ElementTree.ParseError:
        # Not swallowed: a list that isn't XML is couldn't check, raised here without its text.
        raise VendorFailed("R2's list isn't XML") from None
    if root.tag != f"{LIST}ListBucketResult":
        raise VendorFailed("R2's list isn't a ListBucketResult")
    keys = []
    for each in root.iterfind(f"{LIST}Contents/{LIST}Key"):
        if not each.text:
            raise VendorFailed("R2's list gives a key that isn't text")
        keys.append(each.text)
    truncated = root.findtext(f"{LIST}IsTruncated")
    if truncated not in ("true", "false"):
        raise VendorFailed("R2's list says neither that it's truncated nor that it isn't")
    if truncated == "false":
        return keys, None
    token = root.findtext(f"{LIST}NextContinuationToken")
    if not token:
        raise VendorFailed("R2's truncated list gives no token for its next page")
    return keys, token
