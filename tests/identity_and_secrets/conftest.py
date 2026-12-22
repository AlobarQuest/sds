"""A fake secret store, a made-up login service, and made-up clients, values, and actors.

No value here is a real secret.
"""

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN_SERVICE,
    LOGIN_SETTINGS,
    PUBLISHED_KEYS,
)
from sds.identity_and_secrets.login_settings import LOGIN as LOGIN_SETTING
from sds.identity_and_secrets.login_tokens import LoginTokenChecker, SignInTokenChecker
from sds.identity_and_secrets.outbound import Outbound, Permit, Reply
from sds.identity_and_secrets.store import Read, StoreAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.instance.declarations import Declarations
from sds.instance.settings import Settings, read_settings
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind

MADE_UP = "made-up-value-for-tests-1"
ANOTHER_MADE_UP = "made-up-value-for-tests-2"


@dataclass
class FakeStore:
    """A store that answers from a dict, and keeps every name it was asked for.

    `replies` holds, for a name, what the store says: a text, `None` for not there, or any other
    object to stand for a reply that isn't an answer. A name not in `replies` couldn't be checked.
    """

    client: Client
    replies: dict[str, object] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def look_up(self, name: str) -> object:
        self.asked.append(name)
        if name not in self.replies:
            return StoreAnswer(name, Read.COULDNT_CHECK, reason="the fake store wasn't reached")
        reply = self.replies[name]
        if reply is None:
            return StoreAnswer(name, Read.NOT_THERE)
        if isinstance(reply, str):
            return StoreAnswer(name, Read.THE_VALUE, value=SecretValue(reply))
        return reply


@pytest.fixture
def client():
    return Client("Client A", "a login at the client's identity provider")


@pytest.fixture
def other_client():
    return Client("Client B", "a login at the client's identity provider")


@pytest.fixture
def store(client):
    return FakeStore(client, {"database_password": MADE_UP, "unused_token": None})


@pytest.fixture
def held():
    return SecretValue(MADE_UP)


@pytest.fixture
def other_held():
    return SecretValue(ANOTHER_MADE_UP)


@pytest.fixture
def instance_actor():
    return Actor(ActorKind.INSTANCE, "instance-a")


@pytest.fixture
def module_actor():
    return Actor(ActorKind.MODULE, "secret-store-module")


# The login token check's made-up login service. Its keys are made when the tests run, once each,
# and nothing here is a real address's keys, a real login, or a real token.
LOGIN_HOST = "login.example.test"
ISSUER = f"https://{LOGIN_HOST}/application/o/made-up-change-manager/"
KEYS_PATH = "/application/o/made-up-change-manager/jwks/"
KEYS_ADDRESS = f"https://{LOGIN_HOST}{KEYS_PATH}"
AUDIENCE = "made-up-change-manager-client"
LOGIN = "made-up-login-at-the-client"
RSA_KEY_ID = "made-up-rsa-key"
EC_KEY_ID = "made-up-ec-key"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def by_hand(header: dict[str, object], claims: dict[str, object], key: bytes) -> SecretValue:
    """A token put together without the library: HMAC-SHA256 with `key`, or no signature."""
    signing_input = _b64(json.dumps(header).encode()) + "." + _b64(json.dumps(claims).encode())
    signature = hmac.new(key, signing_input.encode(), hashlib.sha256).digest() if key else b""
    return SecretValue(f"{signing_input}.{_b64(signature)}")


@dataclass
class LoginService:
    """A made-up login service: its key pairs, the keys it publishes, and a way to sign tokens."""

    rsa_key: rsa.RSAPrivateKey
    ec_key: ec.EllipticCurvePrivateKey
    stranger_key: rsa.RSAPrivateKey
    # Short keys are quick to make, which is why a published one can't be trusted.
    short_key: rsa.RSAPrivateKey

    def published(self) -> dict[str, object]:
        rsa_key = RSAAlgorithm.to_jwk(self.rsa_key.public_key(), as_dict=True)
        ec_key = ECAlgorithm.to_jwk(self.ec_key.public_key(), as_dict=True)
        return {
            "keys": [
                {**rsa_key, "kid": RSA_KEY_ID, "use": "sig", "alg": "RS256"},
                {**ec_key, "kid": EC_KEY_ID, "use": "sig"},
            ]
        }

    def claims(self, **changed: object) -> dict[str, object]:
        """Claims the instance accepts, with `changed` put in; a value of `None` leaves it out."""
        claims: dict[str, object] = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": LOGIN,
            "exp": int(time.time()) + 300,
            "iat": int(time.time()),
        }
        claims.update(changed)
        return {name: value for name, value in claims.items() if value is not None}

    def token(
        self, claims: dict[str, object] | None = None, *, algorithm: str = "RS256", **header: str
    ) -> SecretValue:
        """A token signed with the service's key for `algorithm`, unless another is given."""
        key = {"RS256": self.rsa_key, "ES256": self.ec_key}[algorithm]
        kid = {"RS256": RSA_KEY_ID, "ES256": EC_KEY_ID}[algorithm]
        headers = {"kid": kid, **header}
        signed = jwt.encode(
            self.claims() if claims is None else claims, key, algorithm=algorithm, headers=headers
        )
        return SecretValue(signed)


@pytest.fixture(scope="session")
def login_service():
    return LoginService(
        rsa_key=rsa.generate_private_key(public_exponent=65537, key_size=2048),
        ec_key=ec.generate_private_key(ec.SECP256R1()),
        stranger_key=rsa.generate_private_key(public_exponent=65537, key_size=2048),
        short_key=rsa.generate_private_key(public_exponent=65537, key_size=1024),
    )


@dataclass
class KeysSender:
    """A sender that gives `reply` to every request, or raises it, and keeps each request."""

    reply: Reply | Exception
    sent: list[tuple[str, str, dict[str, str], bytes | None]] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append((method, url, dict(headers), body))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class WatchedOutbound(Outbound):
    """The outbound guard, keeping each permit it's given so a test can ask it."""

    def __init__(self, sender) -> None:
        super().__init__(sender, sleep=lambda _seconds: None)
        self.permits: list[Permit] = []
        self.credentials: list[object] = []

    def send(self, method, host, path, **kwargs):
        self.permits.append(kwargs["permit"])
        self.credentials.append(kwargs["credential"])
        return super().send(method, host, path, **kwargs)


def keys_reply(published: object, status: int = 200) -> Reply:
    return Reply(status, json.dumps(published).encode())


@pytest.fixture
def keys_sender(login_service):
    return KeysSender(keys_reply(login_service.published()))


@pytest.fixture
def outbound(keys_sender):
    return WatchedOutbound(keys_sender)


@pytest.fixture
def checker(outbound):
    return LoginTokenChecker(
        issuer=ISSUER,
        keys_address=KEYS_ADDRESS,
        audience=AUDIENCE,
        login=LOGIN,
        person=ActorKind.PERSON_AT_THE_CLIENT,
        outbound=outbound,
    )


# The nonce a made-up Change Manager sent with one sign-in.
NONCE = "made-up-nonce-for-one-sign-in"


@pytest.fixture
def sign_in_checker(outbound):
    return SignInTokenChecker(
        issuer=ISSUER, keys_address=KEYS_ADDRESS, audience=AUDIENCE, outbound=outbound
    )


# The login settings as a configuration file says them, each a made-up value above.
LOGIN_SETTING_LINES = {
    LOGIN_SERVICE.name: ISSUER,
    PUBLISHED_KEYS.name: KEYS_ADDRESS,
    CHANGE_MANAGER.name: AUDIENCE,
    LOGIN_SETTING.name: LOGIN,
}


@pytest.fixture
def read_login_settings(tmp_path):
    """The login settings, read from a configuration file that says `LOGIN_SETTING_LINES`, with
    `changes`."""

    def read_text(**changes: str) -> Settings:
        lines = LOGIN_SETTING_LINES | changes
        path = tmp_path / "configuration.toml"
        path.write_text("".join(f'{name} = "{value}"\n' for name, value in lines.items()))
        return read_settings(path, Declarations(LOGIN_SETTINGS))

    return read_text
