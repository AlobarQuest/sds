"""The GitHub adapter: a token for one repository from the landlord's GitHub App.

At each ask it reads the App's private key where it's placed (D-168's shape, `placed_file`), signs
the App's JWT with it (RS256, lasting `JWT_LIFETIME`), and asks GitHub once, through the outbound
guard, for an installation token limited to the one repository: with `PERMISSIONS`, the least a
round needs, for an instance, or with `READ_PERMISSIONS`, for what the landlord itself reads of a
member's code (rule 25). No copy of the key or the JWT is kept between asks.

GitHub's reply is checked before use (rule 30): `201`, a token of printable text no longer than
the caller's contract allows, an expiry with a zone after now and within the contract's longest
lifetime, exactly the permissions asked, and the one repository asked. Anything else raises
`VendorFailed`, whose reason never holds GitHub's text, the key, the JWT, or the token.
"""

import json
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Final

import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord import LONGEST_LIFETIME, LONGEST_TOKEN, TOKEN_CHARACTERS
from sds.identity_and_secrets.landlord_replies import EXPIRES_AT, zoned_time
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused
from sds.identity_and_secrets.placed_file import PlacedCredential, read_placed
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Repository
from sds.landlord.vendors import IssuedToken, VendorFailed

GITHUB: Final = "api.github.com"
TIMEOUT: Final = 30.0
CREATED: Final = 201
PERMISSIONS: Final = {
    "contents": "write",
    "pull_requests": "write",
    "checks": "read",
    "metadata": "read",
    # GitHub serves a branch's required status checks only with Administration read; Verify reads
    # them (rule 10). Read only: nothing here changes a repository's settings.
    "administration": "read",
}
# What the landlord's own reads need (`members_code`): a commit's files, and a compare.
READ_PERMISSIONS: Final = {"contents": "read", "metadata": "read"}
# GitHub takes a JWT that lasts at most ten minutes; a minute back allows for clocks that differ.
JWT_LIFETIME: Final = timedelta(minutes=9)
CLOCK_ALLOWANCE: Final = timedelta(minutes=1)
HEADERS: Final = {
    "Accept": "application/vnd.github+json",
    "Content-Type": "application/json",
    "User-Agent": "sds-landlord/1",
    "X-GitHub-Api-Version": "2022-11-28",
}


class GitHubApp:
    def __init__(
        self,
        app_id: str,
        key: PlacedCredential,
        outbound: Outbound,
        *,
        now: Callable[[], datetime],
    ) -> None:
        self._app_id = app_id
        self._key = key
        self._outbound = outbound
        self._now = now

    def __repr__(self) -> str:
        return f"GitHubApp({self._app_id})"

    def token_for(self, repository: Repository) -> IssuedToken:
        return self._token(repository, PERMISSIONS)

    def read_token_for(self, repository: Repository) -> IssuedToken:
        return self._token(repository, READ_PERMISSIONS)

    def _token(self, repository: Repository, permissions: Mapping[str, str]) -> IssuedToken:
        now = self._now()
        path = f"/app/installations/{repository.installation}/access_tokens"
        body = {"repositories": [repository.name], "permissions": dict(permissions)}
        signed = self._signed(now)
        try:
            reply = self._outbound.send(
                "POST",
                GITHUB,
                path,
                query=(),
                headers=HEADERS,
                permit=lambda method, host, asked: (method, host, asked) == ("POST", GITHUB, path),
                credential=signed,
                body=json.dumps(body).encode(),
                timeout=TIMEOUT,
            )
        except (Refused, NoAnswer, ValueError) as error:
            raise VendorFailed(f"GitHub gave no answer: {type(error).__name__}") from None
        if reply.status != CREATED:
            raise VendorFailed(f"GitHub answered {reply.status}, not {CREATED}")
        return _issued(object_from(reply.body), repository, permissions, now)

    def _signed(self, now: datetime) -> SecretValue:
        key = read_placed(self._key, "the GitHub App's key")
        if isinstance(key, str):
            raise VendorFailed(key)
        claims = {
            "iat": int((now - CLOCK_ALLOWANCE).timestamp()),
            "exp": int((now + JWT_LIFETIME).timestamp()),
            "iss": self._app_id,
        }
        private_key = _private_key(key)
        try:
            return SecretValue(jwt.encode(claims, private_key, algorithm="RS256"))
        except (ValueError, TypeError, jwt.PyJWTError) as error:
            # Not swallowed: a key that can't sign is couldn't check, naming only the error's
            # type, since its text can quote the key.
            raise VendorFailed(f"the GitHub App's key can't sign: {type(error).__name__}") from None


def _private_key(placed: SecretValue) -> RSAPrivateKey:
    try:
        key = load_pem_private_key(placed.reveal().encode(), password=None)
    except (ValueError, TypeError, UnsupportedAlgorithm) as error:
        # Not swallowed: a key that can't be loaded is couldn't check, naming only the error's
        # type, since its text can quote the key.
        raise VendorFailed(
            f"the GitHub App's key can't be loaded: {type(error).__name__}"
        ) from None
    if not isinstance(key, RSAPrivateKey):
        raise VendorFailed("the GitHub App's key isn't an RSA private key")
    return key


def _issued(
    reply: dict[str, object] | None,
    repository: Repository,
    permissions: Mapping[str, str],
    now: datetime,
) -> IssuedToken:
    if reply is None:
        raise VendorFailed("GitHub's reply isn't one JSON object")
    token = reply.get("token")
    if not isinstance(token, str) or len(token) > LONGEST_TOKEN:
        raise VendorFailed("GitHub's token isn't text within the longest length")
    if TOKEN_CHARACTERS.fullmatch(token) is None:
        raise VendorFailed("GitHub's token isn't printable text")
    expiry = zoned_time(reply.get(EXPIRES_AT))
    if expiry is None or not now < expiry <= now + LONGEST_LIFETIME:
        raise VendorFailed("GitHub's expiry isn't a zoned time within the contract's lifetime")
    if reply.get("permissions") != permissions:
        raise VendorFailed("GitHub's token doesn't have exactly the permissions asked")
    if _full_names(reply.get("repositories")) != [repository.full_name.lower()]:
        raise VendorFailed("GitHub's token isn't for the one repository asked")
    return IssuedToken(SecretValue(token), expiry)


def _full_names(repositories: object) -> list[object]:
    if not isinstance(repositories, list):
        return []
    return [
        each["full_name"].lower()
        if isinstance(each, dict) and isinstance(each.get("full_name"), str)
        else None
        for each in repositories
    ]
