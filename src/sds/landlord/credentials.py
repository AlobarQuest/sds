"""Who is asking (D-126). The landlord keeps, for each client, the SHA-256 of that client's
landlord credential, never the credential: a JSON object in its hashes file, each client's name
to the hash in lowercase hex. The file is read at each ask, so a rotated credential is known
without a restart.

A credential is `sdsl_` and 43 characters of base64url, the shape the instance's caller places
(`LANDLORD_CREDENTIAL`). The one it's given is hashed and compared with every client's hash in
constant time; a credential of another shape, or one no hash matches, is nobody.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.secret_shapes import LANDLORD_CREDENTIAL
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.values import SHA256, SecretValue

PREFIX: Final = "sdsl_"
RANDOM_BYTES: Final = 32
BEARER: Final = re.compile(r"Bearer (\S+)")


class HashesError(Exception):
    """The hashes file can't be read whole. The message says what's wrong."""


def new_credential() -> SecretValue:
    """A new landlord credential: 32 random bytes as base64url, without padding."""
    random = base64.urlsafe_b64encode(secrets.token_bytes(RANDOM_BYTES)).rstrip(b"=").decode()
    credential = f"{PREFIX}{random}"
    if LANDLORD_CREDENTIAL.fullmatch(credential) is None:
        raise RuntimeError("a new credential isn't of the landlord credential's shape")
    return SecretValue(credential)


def hash_of(credential: str) -> str:
    return hashlib.sha256(credential.encode()).hexdigest()


def read_hashes(path: Path) -> dict[str, str]:
    """Each client's credential hash, by the client's name."""
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError) as error:
        raise HashesError(f"the hashes can't be read: {type(error).__name__}") from None
    hashes = object_from(text)
    if hashes is None:
        raise HashesError("the hashes aren't one JSON object")
    for client, hashed in hashes.items():
        if RESOURCE_NAME.fullmatch(client) is None:
            raise HashesError("the hashes name a client with what isn't a lowercase DNS label")
        if not isinstance(hashed, str) or SHA256.fullmatch(hashed) is None:
            raise HashesError("a client's hash isn't a SHA-256 in lowercase hex")
    if len(set(hashes.values())) != len(hashes):
        # One credential would be two clients, so which one asks couldn't be known.
        raise HashesError("two clients have the same hash")
    return {client: str(hashed) for client, hashed in hashes.items()}


def write_hashes(path: Path, hashes: Mapping[str, str]) -> None:
    """Replaces the hashes file whole, for the owner alone, so a reader sees the old file or the
    new one."""
    written = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    descriptor = os.open(written, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(descriptor, "w") as file:
            json.dump(dict(hashes), file, indent=2, sort_keys=True)
        os.replace(written, path)
    except BaseException:
        written.unlink(missing_ok=True)
        raise


def who_is_asking(authorization: str | None, hashes: Mapping[str, str]) -> str | None:
    """The client whose credential `authorization` bears, or None when it bears none known."""
    given = BEARER.fullmatch(authorization or "")
    if given is None or LANDLORD_CREDENTIAL.fullmatch(given[1]) is None:
        return None
    hashed = hash_of(given[1]).encode()
    asking = None
    # Every hash is compared, so the time taken doesn't tell which client matched.
    for client, known in hashes.items():
        if hmac.compare_digest(hashed, known.encode()):
            asking = client
    return asking
