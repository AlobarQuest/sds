"""The calls the store and the writer make to Bitwarden's SDK, and what builds the real one.

The SDK is `bitwarden-sdk` 2.1.0. Its client takes the API and identity servers' addresses as
settings and makes its own HTTPS calls, so it can't send through the outbound guard; the addresses
it's given are what confine it.

The store and the writer use the login with an access token, the read of one secret by its ID, and
the update of one secret by its ID, and nothing else. The login is given no state file, so every
process starts a fresh login and no session outlives a revoked token (version 1's lesson,
orchestrator ADR-0055 amendment 1). With no state file the SDK writes nothing to disk. In
`bitwarden-sdk` 2.1.0, `AccessTokenLoginRequest.to_dict` leaves `stateFile` out when it's `None`
(`bitwarden_sdk/schemas.py`, lines 335-336). In `bitwarden-core` 3.0.0, the login reads and writes a
state file only inside `if let Some(state_file)` (`src/auth/login/access_token.rs`, lines 31-32 and
79-82), and so does renewing the session (`src/auth/renew.rs`, line 72).
"""

from typing import Protocol
from uuid import UUID

from bitwarden_sdk import BitwardenClient, ClientSettings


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


class RealSdk:
    """The SDK's client, asked for the three calls only."""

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


def settings_for(api_url: str, identity_url: str) -> ClientSettings:
    """Only the two addresses; the SDK's defaults hold for the rest. The SDK reads settings it
    can't parse as none and then uses bitwarden.com's servers, so nothing else is set."""
    return ClientSettings(api_url=api_url, identity_url=identity_url)


def real_sdk(api_url: str, identity_url: str) -> RealSdk:
    """The SDK's client for the two addresses. Building it reaches nothing."""
    return RealSdk(BitwardenClient(settings_for(api_url, identity_url)))
