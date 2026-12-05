"""Who a signed login token names: the one login, refused, or couldn't check (HQ decisions D-106
and D-128; rules 7, 11, 23, 30, and 31).

A checker serves one instance, and checks for one person: a person at the client, for a client's
token, or the Warden, for the Warden's. It's built from the login service's issuer (on a lowercase
DNS name, with no path, or a plain one), the address of the keys that service publishes (on the
issuer's host), the one audience the tokens are made for (the client's Change Manager, or the
Warden's system-wide view), the one login it accepts, and the kind of person it names, one of
`PEOPLE`. Each address holds only the characters `address_characters` allows, the test the
`HttpsAddress` setting kind uses: printable ASCII, with no control character, escaped or not.
Each starts with `https://`, written in lowercase as the setting kind requires. Neither address
holds a user, a port (an empty one included), a `?`, or a `#`, and neither path a dot segment,
escaped or not. The `CheckerRefusedError` it raises names the part it refuses by type, or no part
for a person that isn't one of `PEOPLE`; the issuer is judged first. A token is accepted only when
it passes all four checks: it's signed by the service, against a key the service publishes, and
names the service as its issuer; its audience is the one audience, alone; its subject (`sub`) is
the one login; and it has an expiry (`exp`) that hasn't passed, give or take `LEEWAY_SECONDS` for
a clock that's a little off. `sub` names the login because the login service's playbook gives it as
the stable identifier of a user. A token missing `iss`, `aud`, `sub`, or `exp` is refused, and so
is one whose `nbf` or `iat` is still ahead.

Only the algorithms in `ALGORITHMS` are accepted: asymmetric, never `none`, never an HMAC. The key
decides the algorithm: a token's header must name the algorithm of the published key its key id
names, and the library is given only that algorithm and that key.

The keys are fetched on every check, through the outbound guard, with a GET to the one keys
address and no credential; nothing is kept between checks. A reply that isn't a JSON object with a
`keys` list, each key a public signing key of a type `ALGORITHMS` uses, with a key id no other key
shares, can't be used. Keys that can't be fetched or used, or a check that errors, give couldn't
check: never refused and never who it is, so nothing is recorded. A token that isn't ASCII, or whose
header can't be read (too deeply nested included), is refused as not a token before any fetch.

The token is a secret's value. No answer, reason, or error repeats it, any part of it, or any of
its claims: a reason is a fixed text, with an error's type at most. Nothing here logs.
"""

import json
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn
from urllib.parse import unquote, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt import PyJWK
from jwt.exceptions import (
    DecodeError,
    ExpiredSignatureError,
    ImmatureSignatureError,
    InvalidAlgorithmError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidSubjectError,
    InvalidTokenError,
    MissingRequiredClaimError,
)

from sds.identity_and_secrets.address_characters import (
    QUERY_OR_FRAGMENT,
    holds_only_address_characters,
    starts_with_https_scheme,
)
from sds.identity_and_secrets.outbound import DOT_SEGMENTS, HOST, PATH, NoAnswer, Outbound, Refused
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.orchestrator.actors import PEOPLE, Actor, ActorKind

# Each allowed algorithm, with the key type, and curve if any, that signs with it.
ALGORITHMS: Final = {"RS256": ("RSA", None), "ES256": ("EC", "P-256")}
REQUIRED_CLAIMS: Final = ("iss", "aud", "sub", "exp")
# NIST SP 800-131A's least size for an RSA signing key.
SHORTEST_RSA_BITS: Final = 2048
# A clock that's a little off doesn't refuse a token just made or just expiring.
LEEWAY_SECONDS: Final = 30
KEYS_TIMEOUT_SECONDS: Final = 10.0
HEADERS: Final = {"Accept": "application/json", "User-Agent": "sds-login-token-check/1"}
# A published key's private parts: a key that holds one isn't a published public key.
PRIVATE_PARTS: Final = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth", "k"})


class Checked(Enum):
    WHO_IT_IS = "who it is"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a check has three answers; compare it with `is`")


class Refusal(Enum):
    NOT_A_TOKEN = "it isn't a well-formed token"
    NOT_SIGNED_BY_THE_SERVICE = "it isn't signed by the login service with a key it publishes"
    NOT_FOR_THIS_AUDIENCE = "it wasn't made for the one audience this check accepts"
    NOT_THE_LOGIN = "it doesn't name the one login this check accepts"
    OUT_OF_ITS_TIME = "it has no expiry, has expired, or isn't valid yet"


@dataclass(frozen=True)
class TokenAnswer:
    """One check's answer. Only who it is names an actor, a person at the client or the Warden
    (D-128); only refused names a check that failed; couldn't check gives its reason."""

    answer: Checked
    actor: Actor | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Checked) or not isinstance(self.reason, str):
            raise ValueError("an answer is who it is, refused, or couldn't check")
        is_who = self.answer is Checked.WHO_IT_IS
        if is_who is not (isinstance(self.actor, Actor) and self.actor.kind in PEOPLE):
            raise ValueError("only who it is names an actor, and always a person")
        if (self.answer is Checked.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("only a refusal names which check failed, and always does")
        if isinstance(self.refusal, Refusal):
            # A refusal's reason is the check it names, and nothing else.
            if self.reason not in ("", self.refusal.value):
                raise ValueError("a refusal's reason is the check that failed")
            object.__setattr__(self, "reason", self.refusal.value)
        elif (self.answer is Checked.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason; who it is gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a check has three answers; compare its `answer` with `is`")


class _CouldntCheck(Exception):
    """The keys can't be fetched or used. Its text is a fixed reason, never a reply's content."""


# Each exception the library raises for a token that fails a check, with the check it failed.
# Anything else it raises isn't a token's failure, and gives couldn't check.
_FAILED: Final = (
    (ExpiredSignatureError, Refusal.OUT_OF_ITS_TIME),
    (ImmatureSignatureError, Refusal.OUT_OF_ITS_TIME),
    (InvalidSignatureError, Refusal.NOT_SIGNED_BY_THE_SERVICE),
    (InvalidAlgorithmError, Refusal.NOT_SIGNED_BY_THE_SERVICE),
    (InvalidIssuerError, Refusal.NOT_SIGNED_BY_THE_SERVICE),
    (InvalidAudienceError, Refusal.NOT_FOR_THIS_AUDIENCE),
    (InvalidSubjectError, Refusal.NOT_THE_LOGIN),
    (DecodeError, Refusal.NOT_A_TOKEN),
    (InvalidTokenError, Refusal.NOT_A_TOKEN),
)
_MISSING: Final = {
    "iss": Refusal.NOT_SIGNED_BY_THE_SERVICE,
    "aud": Refusal.NOT_FOR_THIS_AUDIENCE,
    "sub": Refusal.NOT_THE_LOGIN,
    "exp": Refusal.OUT_OF_ITS_TIME,
}


class Part(Enum):
    """A part the checker is built from, as its refusals name it."""

    ISSUER = "issuer"
    KEYS_ADDRESS = "keys address"
    AUDIENCE = "audience"
    LOGIN = "login"


class CheckerRefusedError(ValueError):
    """The checker can't be built from what it's given. `part` is the part it refuses, or None
    when the refusal isn't about one of them. The text is fixed and never holds a value."""

    def __init__(self, message: str, part: Part | None = None) -> None:
        super().__init__(message)
        self.part = part


class LoginTokenChecker:
    def __init__(
        self,
        *,
        issuer: str,
        keys_address: str,
        audience: str,
        login: str,
        person: ActorKind,
        outbound: Outbound,
    ) -> None:
        """Refuses a bad part with a `CheckerRefusedError` that names it, never repeating its
        value. A person that isn't one of `PEOPLE` is refused with no part."""
        # The issuer is judged whole before the keys address is compared with it, so a bad host
        # both share is refused by the issuer's name.
        issuer_host = _https_host(issuer, Part.ISSUER)
        if HOST.fullmatch(issuer_host) is None:
            raise CheckerRefusedError("the issuer is on a lowercase DNS name", Part.ISSUER)
        issuer_path = urlsplit(issuer).path
        if issuer_path and not _plain_path(issuer_path):
            raise CheckerRefusedError(
                "the issuer has no path, or a plain one with no dot segment", Part.ISSUER
            )
        keys_host = _https_host(keys_address, Part.KEYS_ADDRESS)
        keys_path = urlsplit(keys_address).path
        if keys_host != issuer_host:
            raise CheckerRefusedError(
                "the keys address is on the issuer's host, with no port", Part.KEYS_ADDRESS
            )
        if not _plain_path(keys_path):
            raise CheckerRefusedError(
                "the keys address has a path, with no dot segment", Part.KEYS_ADDRESS
            )
        for part, value in ((Part.AUDIENCE, audience), (Part.LOGIN, login)):
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise CheckerRefusedError(
                    f"the {part.value} is text, not blank, with no space around it", part
                )
        if not isinstance(outbound, Outbound):
            raise CheckerRefusedError("the keys are fetched only through the outbound guard")
        if not isinstance(person, ActorKind) or person not in PEOPLE:
            raise CheckerRefusedError("the checker checks for a person at the client or the Warden")
        self._issuer = issuer
        self._keys_host = keys_host
        self._keys_path = keys_path
        self._audience = audience
        self._login = login
        self._person = person
        self._outbound = outbound

    def check(self, token: SecretValue) -> TokenAnswer:
        """Who `token` names: the one login, a refusal naming the check that failed, or couldn't
        check."""
        if not isinstance(token, SecretValue):
            raise TypeError("a login token is taken only as a secret's value")
        # A token is base64url parts joined by dots: ASCII text, never anything else.
        if not token.reveal().isascii():
            return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_A_TOKEN)
        try:
            header = jwt.get_unverified_header(token.reveal())
        except (InvalidTokenError, RecursionError):
            # Not swallowed: a header that can't be read is refused as not a token.
            return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_A_TOKEN)
        except Exception as error:
            # Not swallowed: reading the header errored, which gives couldn't check, naming only
            # the error's type, since its text can hold the token. Nothing here logs.
            return _couldnt_check(f"reading the header raised {type(error).__name__}", token)
        algorithm, key_id = header.get("alg"), header.get("kid")
        if not isinstance(algorithm, str):
            return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_A_TOKEN)
        if algorithm not in ALGORITHMS:
            return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)
        try:
            keys = self._published_keys()
        except _CouldntCheck as error:
            return _couldnt_check(str(error), token)
        key = keys.get(key_id) if isinstance(key_id, str) else None
        if key is None or key.algorithm_name != algorithm:
            return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)
        return self._verified(token, key)

    def _verified(self, token: SecretValue, key: PyJWK) -> TokenAnswer:
        try:
            jwt.decode(
                token.reveal(),
                key=key,
                algorithms=[key.algorithm_name],
                audience=self._audience,
                issuer=self._issuer,
                subject=self._login,
                leeway=LEEWAY_SECONDS,
                options={"require": list(REQUIRED_CLAIMS), "strict_aud": True},
            )
        except MissingRequiredClaimError as error:
            return TokenAnswer(Checked.REFUSED, refusal=_MISSING[error.claim])
        except InvalidTokenError as error:
            refusal = next(refusal for kind, refusal in _FAILED if isinstance(error, kind))
            return TokenAnswer(Checked.REFUSED, refusal=refusal)
        except Exception as error:
            # Not swallowed: a check that errors gives couldn't check, the third answer, naming
            # only the error's type, since the library's text can hold the token. Nothing logs.
            return _couldnt_check(f"the check raised {type(error).__name__}", token)
        return TokenAnswer(Checked.WHO_IT_IS, actor=Actor(self._person, self._login))

    def _published_keys(self) -> dict[str, PyJWK]:
        """The keys the service publishes, by key id, each bound to its one algorithm."""
        try:
            reply = self._outbound.send(
                "GET",
                self._keys_host,
                self._keys_path,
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
            raise _CouldntCheck(f"the keys couldn't be fetched: {error}") from None
        if reply.status != 200:
            raise _CouldntCheck(f"the keys address answered {reply.status}")
        try:
            published = json.loads(reply.body)
        except (ValueError, RecursionError):
            # Not swallowed: a reply that isn't JSON gives couldn't check. Nothing here logs.
            raise _CouldntCheck("the keys reply isn't JSON") from None
        return _keys_from(published)

    def _permit(self, method: str, host: str, path: str) -> bool:
        return method == "GET" and host == self._keys_host and path == self._keys_path


def _https_host(address: object, part: Part) -> str:
    """The host, as written, of an address that starts `https://` in lowercase, of the characters an
    address may hold, with no user, port (an empty one included), query, or fragment."""
    if not isinstance(address, str):
        raise CheckerRefusedError(f"the {part.value} is an https:// address", part)
    # Reading an address drops a tab, CR, or LF inside it, and a bare "?" or "#", so each is
    # refused before it's read.
    if not holds_only_address_characters(address):
        raise CheckerRefusedError(
            f"the {part.value} is an https:// address of printable ASCII, with no space or"
            " control character, escaped or not",
            part,
        )
    # Reading an address lowercases its scheme, so the scheme is judged as written.
    if not starts_with_https_scheme(address):
        raise CheckerRefusedError(
            f"the {part.value} is an address that starts with a lowercase https://", part
        )
    if QUERY_OR_FRAGMENT & set(address):
        raise CheckerRefusedError(
            f"the {part.value} is an https:// address, with no query or fragment", part
        )
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError:
        # Not swallowed: an address that can't be read is refused, by the part's name.
        raise CheckerRefusedError(f"the {part.value} is an https:// address", part) from None
    if not parts.hostname:
        raise CheckerRefusedError(f"the {part.value} is an https:// address, with a host", part)
    # Reading an address gives no port for an empty one, so a netloc that ends in ":" is a port.
    if parts.username is not None or port is not None or parts.netloc.endswith(":"):
        raise CheckerRefusedError(
            f"the {part.value} is an https:// address, with no user or port", part
        )
    return parts.netloc


def _plain_path(path: str) -> bool:
    """Whether `path` holds only a URL path's characters, and no dot segment, escaped or not. The
    guard refuses such a segment; so does the checker, at once, for the paths it's built from."""
    return PATH.fullmatch(path) is not None and not DOT_SEGMENTS & set(unquote(path).split("/"))


def _keys_from(published: object) -> dict[str, PyJWK]:
    """Published keys of the documented shape, by key id. Any other shape can't be used."""
    if not isinstance(published, dict) or not isinstance(published.get("keys"), list):
        raise _CouldntCheck("the keys reply isn't a JSON object with a keys list")
    listed = published["keys"]
    if not listed:
        raise _CouldntCheck("the login service publishes no keys")
    keys: dict[str, PyJWK] = {}
    for key in listed:
        key_id, algorithm = _shape_of(key)
        if key_id in keys:
            raise _CouldntCheck("two published keys share a key id")
        try:
            parsed = PyJWK(key, algorithm=algorithm)
        except Exception as error:
            # Not swallowed: a key that doesn't parse gives couldn't check, naming the error's
            # type only. Nothing here logs.
            raise _CouldntCheck(f"a published key doesn't parse: {type(error).__name__}") from None
        if isinstance(parsed.key, RSAPublicKey) and parsed.key.key_size < SHORTEST_RSA_BITS:
            raise _CouldntCheck("a published RSA key is too short to trust")
        keys[key_id] = parsed
    return keys


def _shape_of(key: object) -> tuple[str, str]:
    """A published key's id, and the one algorithm on the list that its type signs with."""
    if not isinstance(key, dict):
        raise _CouldntCheck("a published key isn't a JSON object")
    key_id = key.get("kid")
    if not isinstance(key_id, str) or not key_id:
        raise _CouldntCheck("a published key has no key id")
    if PRIVATE_PARTS & key.keys():
        raise _CouldntCheck("a published key holds a private part")
    if key.get("use", "sig") != "sig":
        raise _CouldntCheck("a published key isn't for signing")
    shape = (key.get("kty"), key.get("crv"))
    found = [name for name, signs in ALGORITHMS.items() if signs == shape]
    if not found or key.get("alg", found[0]) != found[0]:
        raise _CouldntCheck("a published key isn't of a type and algorithm on the list")
    return key_id, found[0]


def _couldnt_check(reason: str, token: SecretValue) -> TokenAnswer:
    return TokenAnswer(Checked.COULDNT_CHECK, reason=scrub(reason, [token]))
