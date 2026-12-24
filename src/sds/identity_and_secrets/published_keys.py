"""The keys the login service publishes, which `sds.identity_and_secrets.login_tokens` checks a
token's signature against (rule 30).

They're fetched through the outbound guard, with a GET to the one keys address and no credential,
and kept for `KEPT_SECONDS`, counted from just before the fetch. Keys older than that are never
used. A token that names a key not among the kept ones causes one fresh fetch, so a key the service
just started to publish works soon; at most one such fetch is made in `UNKNOWN_KEY_SECONDS`, however
many such tokens arrive. Only one fetch is under way at a time, and a check that waited for one
takes what it gave. A check whose key is kept waits for none.

A fetch that fails raises `KeysUnreadError`, which is couldn't check. It's never kept: with no keys
to use, the next check fetches again. While keys are kept, a key that isn't among them couldn't be
checked until the next fresh fetch it may cause, and every kept key goes on being used until it's
too old.

A reply is a JSON object with a `keys` list. A key of a kind SDS doesn't use is skipped: another key
type or curve, one for encryption, or one that signs with another algorithm of its type. Each other
key is a public signing key of a type `ALGORITHMS` uses, with a key id no other such key shares, or
the whole reply can't be used; nor can one with no key SDS uses. Nothing here logs.
"""

import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt import PyJWK

from sds.checks.json_object import object_from
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused

# Each allowed algorithm, with the key type, and curve if any, that signs with it.
ALGORITHMS: Final = {"RS256": ("RSA", None), "ES256": ("EC", "P-256")}
# The other algorithms a key of each type may be for (IANA's JOSE registry): a key that names one is
# for a use SDS doesn't have. Any other name on a key is a mistake in it.
OTHER_ALGORITHMS: Final = {
    "RSA": frozenset(
        {
            *("RS384", "RS512", "PS256", "PS384", "PS512", "RSA1_5"),
            *("RSA-OAEP", "RSA-OAEP-256", "RSA-OAEP-384", "RSA-OAEP-512"),
        }
    ),
    "EC": frozenset({"ECDH-ES", "ECDH-ES+A128KW", "ECDH-ES+A192KW", "ECDH-ES+A256KW"}),
}
# NIST SP 800-131A's least size for an RSA signing key.
SHORTEST_RSA_BITS: Final = 2048
KEPT_SECONDS: Final = 5 * 60
UNKNOWN_KEY_SECONDS: Final = 30
KEYS_TIMEOUT_SECONDS: Final = 10.0
HEADERS: Final = {"Accept": "application/json", "User-Agent": "sds-login-token-check/1"}
# A published key's private parts: a key that holds one isn't a published public key.
PRIVATE_PARTS: Final = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth", "k"})


class KeysUnreadError(Exception):
    """The keys can't be fetched or used. Its text is a fixed reason, never a reply's content."""


@dataclass(frozen=True)
class _Kept:
    keys: Mapping[str, PyJWK]
    at: float


class PublishedKeys:
    """Any thread may ask."""

    def __init__(self, host: str, path: str, outbound: Outbound) -> None:
        self._host = host
        self._path = path
        self._outbound = outbound
        self._turn = threading.Lock()
        self._kept: _Kept | None = None
        # How many fetches ended, and why the last one failed, or None.
        self._ended = 0
        self._failed: str | None = None
        # When a key that isn't among the kept ones last caused a fetch.
        self._unknown_at: float | None = None

    def key(self, key_id: str) -> PyJWK | None:
        """The published key by that id, bound to its one algorithm, or None when the service
        publishes none SDS uses. Raises `KeysUnreadError` when that can't be told."""
        before = self._ended
        kept = self._in_time()
        if kept is not None and key_id in kept:
            return kept[key_id]
        with self._turn:
            kept = self._in_time()
            if kept is not None and key_id in kept:
                return kept[key_id]
            waited_for_one = self._ended != before
            if waited_for_one or (kept is not None and self._fetched_for_one_lately()):
                if self._failed is not None:
                    raise KeysUnreadError(self._failed)
                if kept is not None:
                    return None
            return self._fetched_for(key_id)

    def _in_time(self) -> Mapping[str, PyJWK] | None:
        kept = self._kept
        if kept is None or time.monotonic() - kept.at > KEPT_SECONDS:
            return None
        return kept.keys

    def _fetched_for_one_lately(self) -> bool:
        at = self._unknown_at
        return at is not None and time.monotonic() - at < UNKNOWN_KEY_SECONDS

    def _fetched_for(self, key_id: str) -> PyJWK | None:
        """The key by that id, from a fetch made now, whose keys are kept in place of any others."""
        asked = time.monotonic()
        if self._in_time() is not None:
            # Others are kept, so it's a key not among them that causes this one.
            self._unknown_at = asked
        try:
            keys = self._fetch()
        except KeysUnreadError as error:
            # Not swallowed: raised again, and its reason is given to each check that waited.
            self._failed = str(error)
            raise
        else:
            self._failed = None
            self._kept = _Kept(keys, asked)
        finally:
            self._ended += 1
        if key_id not in keys:
            self._unknown_at = asked
        return keys.get(key_id)

    def _fetch(self) -> dict[str, PyJWK]:
        try:
            reply = self._outbound.send(
                "GET",
                self._host,
                self._path,
                query=(),
                headers=HEADERS,
                permit=self._permit,
                credential=None,
                body=None,
                timeout=KEYS_TIMEOUT_SECONDS,
            )
        except (NoAnswer, Refused) as error:
            # Not swallowed: no answer, or a request the guard won't send, gives couldn't check,
            # with the guard's reason, which names no value held. Nothing here logs.
            raise KeysUnreadError(f"the keys couldn't be fetched: {error}") from None
        if reply.status != 200:
            raise KeysUnreadError(f"the keys address answered {reply.status}")
        published = object_from(reply.body)
        if published is None:
            raise KeysUnreadError("the keys reply isn't a JSON object")
        return _keys_from(published)

    def _permit(self, method: str, host: str, path: str) -> bool:
        return method == "GET" and host == self._host and path == self._path


def _keys_from(published: Mapping[str, object]) -> dict[str, PyJWK]:
    """Each published key SDS uses, by key id. Any shape but the documented one can't be used."""
    listed = published.get("keys")
    if not isinstance(listed, list):
        raise KeysUnreadError("the keys reply isn't a JSON object with a keys list")
    keys: dict[str, PyJWK] = {}
    for key in listed:
        algorithm = _algorithm_of(key)
        if algorithm is None:
            continue
        key_id = _key_id_of(key)
        if key_id in keys:
            raise KeysUnreadError("two published keys share a key id")
        try:
            parsed = PyJWK(key, algorithm=algorithm)
        except Exception as error:
            # Not swallowed: a key that doesn't parse gives couldn't check, naming the error's
            # type only. Nothing here logs.
            raise KeysUnreadError(
                f"a published key doesn't parse: {type(error).__name__}"
            ) from None
        if isinstance(parsed.key, RSAPublicKey) and parsed.key.key_size < SHORTEST_RSA_BITS:
            raise KeysUnreadError("a published RSA key is too short to trust")
        keys[key_id] = parsed
    if not keys:
        raise KeysUnreadError("the login service publishes no key SDS can use")
    return keys


def _algorithm_of(key: object) -> str | None:
    """The one algorithm on the list that the key's type signs with, or None for a key of a kind
    SDS doesn't use."""
    if not isinstance(key, dict):
        raise KeysUnreadError("a published key isn't a JSON object")
    kind, curve, use = key.get("kty"), key.get("crv"), key.get("use", "sig")
    if not isinstance(kind, str) or not isinstance(use, str):
        raise KeysUnreadError("a published key doesn't say its type or its use as text")
    if use == "enc":
        return None
    of_its_type = {name: shape for name, shape in ALGORITHMS.items() if shape[0] == kind}
    if not of_its_type:
        return None
    [(algorithm, (_, its_curve))] = of_its_type.items()
    if curve != its_curve:
        if its_curve is not None and isinstance(curve, str):
            return None
        raise KeysUnreadError("a published key's curve isn't one its type has")
    named = key.get("alg", algorithm)
    if isinstance(named, str) and named in OTHER_ALGORITHMS[kind]:
        return None
    if named != algorithm or use != "sig":
        raise KeysUnreadError("a published key names a use or an algorithm its type doesn't have")
    return algorithm


def _key_id_of(key: Mapping[str, object]) -> str:
    key_id = key.get("kid")
    if not isinstance(key_id, str) or not key_id:
        raise KeysUnreadError("a published key has no key id")
    if PRIVATE_PARTS & key.keys():
        raise KeysUnreadError("a published key holds a private part")
    return key_id
