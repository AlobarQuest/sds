"""A fake Bitwarden SDK, and made-up clients, IDs, values, and a token. Nothing here is real.

Every ID and the token are made when a test runs; the token has the BWS access token's shape, and
the parts read it from a made-up placed source that counts its reads. The fake answers with the
SDK's own reply classes, so a test's reply has the shape the real SDK gives.
"""

from dataclasses import dataclass, field
from typing import Any

import pytest
from bitwarden_sdk import (
    ResponseForSecretResponse,
    SecretResponse,
)

from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.store import BitwardenStore
from sds.modules.bitwarden.temporary import BitwardenTemporarySecrets, temporary_key
from sds.modules.bitwarden.writer import BitwardenWriter
from tests.fakes.bitwarden.conftest import MADE_UP_VALUE, FakeSdk, a_token, an_id, secret
from tests.identity_and_secrets.placed_file.conftest import Source, source_of

API = "https://api.made-up.example"
IDENTITY = "https://identity.made-up.example"
WORK = "made-up rotation of the database password"


@dataclass
class Made:
    """One client's made-up store parts, and the fake that stands for Bitwarden."""

    client: Client
    organization_id: str
    project_id: str
    other_project_id: str
    ids: dict[str, str]
    token: SecretValue
    source: Source
    sdk: FakeSdk
    built_for: list[tuple[str, str]] = field(default_factory=list)

    def factory(self, api_url: str, identity_url: str) -> FakeSdk:
        self.built_for.append((api_url, identity_url))
        return self.sdk

    def store(self, **changed: object) -> BitwardenStore:
        # Any: a test gives a part of the wrong type on purpose, to see it refused.
        parts: dict[str, Any] = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": self.ids,
            "token": self.source,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenStore(**parts)

    def writer(self, **changed: object) -> BitwardenWriter:
        # Any: as for `store`.
        parts: dict[str, Any] = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": self.ids,
            "writable": {"database_password"},
            "token": self.source,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenWriter(**parts)

    def temporary(self, **changed: object) -> BitwardenTemporarySecrets:
        # Any: as for `store`.
        parts: dict[str, Any] = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": self.ids,
            "writable": {"database_password"},
            "token": self.source,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenTemporarySecrets(**parts)

    def holds_temporary(
        self,
        work: str = WORK,
        name: str = "database_password",
        value: str = MADE_UP_VALUE,
        project_id: str | None = None,
        key: str | None = None,
    ) -> str:
        """Puts a temporary secret for `work` and `name` at Bitwarden, in SDS's own project unless
        another is given, and returns its new ID."""
        secret_id = an_id()
        self.sdk.replies[secret_id] = self.secret(
            secret_id,
            self.organization_id,
            self.project_id if project_id is None else project_id,
            value,
            temporary_key(work, name) if key is None else key,
        )
        return secret_id

    an_id = staticmethod(an_id)
    secret = staticmethod(secret)

    def holds(
        self, name: str, value: str = MADE_UP_VALUE, key: str = "made_up_key", note: str = ""
    ) -> str:
        """Puts `value`, with `key` and `note`, at Bitwarden under the ID the map gives `name`,
        and returns that ID."""
        self.sdk.replies[self.ids[name]] = self.secret(
            self.ids[name], self.organization_id, self.project_id, value, key, note
        )
        return self.ids[name]

    def value_at(self, name: str) -> str:
        """The value the fake Bitwarden holds for `name`."""
        reply = self.sdk.replies[self.ids[name]]
        assert isinstance(reply, ResponseForSecretResponse)
        assert isinstance(reply.data, SecretResponse)
        return reply.data.value


@pytest.fixture
def made() -> Made:
    token = a_token()
    return Made(
        client=Client("made_up_client", "made-up identification"),
        organization_id=an_id(),
        project_id=an_id(),
        other_project_id=an_id(),
        ids={"database_password": an_id(), "api_key": an_id()},
        token=token,
        source=source_of(token),
        sdk=FakeSdk(),
    )
