"""The calls the store, the writer, and the temporary secrets' part make to Bitwarden's SDK, and
what builds the real one.

The SDK is `bitwarden-sdk` 2.1.0. Its client takes the API and identity servers' addresses as
settings and makes its own HTTPS calls, so it can't send through the outbound guard; the addresses
it's given are what confine it.

They use the login with an access token, the read of one secret by its ID, the update of one secret
by its ID, the list of the organization's secrets' IDs, keys, and projects, the create of one secret
in one project, and the delete of secrets by their IDs, and nothing else. The login is given no
state file, so every process starts a fresh login and no session outlives a revoked token (version
1's lesson, orchestrator ADR-0055 amendment 1). With no state file the SDK writes nothing to disk.
In `bitwarden-sdk` 2.1.0, `AccessTokenLoginRequest.to_dict` leaves `stateFile` out when it's `None`
(`bitwarden_sdk/schemas.py`, lines 335-336). In `bitwarden-core` 3.0.0, the login reads and writes a
state file only inside `if let Some(state_file)` (`src/auth/login/access_token.rs`, lines 31-32 and
79-82), and so does renewing the session (`src/auth/renew.rs`, line 72).

Each call is stopped at a time limit, and freezes nothing else while it runs: the SDK's native part
runs in a process of its own (`stoppable`).
"""

from typing import Final, Protocol
from uuid import UUID

from bitwarden_sdk import BitwardenClient, ClientSettings

from sds.identity_and_secrets.outbound import seconds
from sds.modules.bitwarden.stoppable import StoppableClient

# The seconds one call may take where no setting says. `settings.TIME_LIMIT` is the instance's.
DEFAULT_TIME_LIMIT: Final = 30


class Sdk(Protocol):
    """What the store asks of the SDK. Tests stand a fake here."""

    def login(self, access_token: str) -> object: ...

    def get(self, secret_id: str) -> object: ...

    def update(
        self,
        organization_id: str,
        secret_id: str,
        key: str,
        value: str,
        note: str,
        project_ids: list[UUID],
    ) -> object: ...

    def list_secrets(self, organization_id: str) -> object: ...

    def create(
        self, organization_id: str, key: str, value: str, note: str, project_ids: list[UUID]
    ) -> object: ...

    def delete(self, secret_ids: list[str]) -> object: ...


class RealSdk:
    """The SDK's client, asked for those calls only."""

    def __init__(self, client: BitwardenClient) -> None:
        self._client = client

    def login(self, access_token: str) -> object:
        return self._client.auth().login_access_token(access_token)

    def get(self, secret_id: str) -> object:
        return self._client.secrets().get(secret_id)

    def update(
        self,
        organization_id: str,
        secret_id: str,
        key: str,
        value: str,
        note: str,
        project_ids: list[UUID],
    ) -> object:
        return self._client.secrets().update(
            organization_id, secret_id, key, value, note, project_ids
        )

    def list_secrets(self, organization_id: str) -> object:
        return self._client.secrets().list(organization_id)

    def create(
        self, organization_id: str, key: str, value: str, note: str, project_ids: list[UUID]
    ) -> object:
        # The SDK's annotation asks for a UUID, and its request sends `str()` of whatever it's
        # given (`schemas.py`, `SecretCreateRequest.to_dict`), so the ID's text is sent as is.
        return self._client.secrets().create(UUID(organization_id), key, value, note, project_ids)

    def delete(self, secret_ids: list[str]) -> object:
        return self._client.secrets().delete(secret_ids)


def settings_for(api_url: str, identity_url: str) -> ClientSettings:
    """Only the two addresses; the SDK's defaults hold for the rest. The SDK reads settings it
    can't parse as none and then uses bitwarden.com's servers, so nothing else is set."""
    return ClientSettings(api_url=api_url, identity_url=identity_url)


def real_sdk(api_url: str, identity_url: str, time_limit: float = DEFAULT_TIME_LIMIT) -> RealSdk:
    """The SDK's client for the two addresses, each call stopped at `time_limit` seconds. Building
    it reaches nothing."""
    return RealSdk(StoppableClient(settings_for(api_url, identity_url), seconds(time_limit)))
