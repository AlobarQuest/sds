"""Two made-up clients whose secrets are at one fake Bitwarden, each in a project of its own, read
and written by the real adapters. Each client has an instance, a Change Manager, and a record of
its own. No value here is a real credential."""

from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL_KEPT
from sds.identity_and_secrets.rotation import Rotation
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.store import BitwardenStore
from sds.modules.bitwarden.temporary import BitwardenTemporarySecrets
from sds.modules.bitwarden.writer import BitwardenWriter
from tests.fakes.bitwarden.conftest import FakeSdk, a_token, an_id, secret
from tests.identity_and_secrets.placed_file.conftest import source_of
from tests.identity_and_secrets.rotation.conftest import (
    CONTAINER,
    SECRET,
    ChangeManager,
    Instance,
    Vault,
    World,
)
from tests.members_and_directives.rotation.conftest import RotationFlow

API = "https://api.made-up.example"
IDENTITY = "https://identity.made-up.example"


@dataclass
class OneClient:
    """One client: its project at Bitwarden, and its flow over its own record."""

    client: Client
    organization_id: str
    sdk: FakeSdk
    project_id: str = field(default_factory=an_id)
    secret_id: str = field(default_factory=an_id)

    def __post_init__(self):
        self.old = SecretValue(f"made-up-old-of-{self.client.name}")
        self.new = SecretValue(f"made-up-new-of-{self.client.name}")
        self.sdk.replies[self.secret_id] = secret(
            self.secret_id, self.organization_id, self.project_id, self.old.reveal()
        )
        self.change_manager = ChangeManager(placed=self.old)
        self.instance = Instance(ChangeManagerCredential([self.old.fingerprint]))
        world = World(Vault(self.client), self.change_manager, self.instance, self._rotation())
        self.flow = RotationFlow(world)

    def _rotation(self):
        parts = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": {SECRET: self.secret_id},
            "token": source_of(a_token()),
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": lambda api_url, identity_url: self.sdk,
        }
        copies = {CHANGE_MANAGER_CREDENTIAL_KEPT: SECRET}
        return Rotation(
            client=self.client,
            store=BitwardenStore(**parts),
            writer=BitwardenWriter(**parts, writable={SECRET}),
            temporaries=BitwardenTemporarySecrets(**parts, writable={SECRET}, copies=copies),
            place=self.change_manager.place,
            container=CONTAINER,
            accepted=self.instance.accepted,
            opens=self.instance.opens,
            taken=lambda: self.instance.opens(self.change_manager.placed),
            health=self.change_manager.health,
            new_value=lambda: self.new,
        )

    def stored(self):
        """Every secret in this client's project: its ID, key, and value."""
        return {
            (str(each.id), each.key, each.value)
            for each in self.sdk.held()
            if str(each.project_id) == self.project_id
        }

    def everything(self):
        """All that's this client's: its store, its record, what's placed, and what opens it."""
        return (
            self.stored(),
            tuple(self.flow.record.kept),
            self.change_manager.placed,
            tuple(self.change_manager.places),
            self.instance.accepted.opens(self.old),
            self.instance.accepted.opens(self.new),
        )


@pytest.fixture
def two():
    """The two clients, in one organization at one Bitwarden."""
    organization_id, sdk = an_id(), FakeSdk()
    return tuple(
        OneClient(Client(name, "a made-up login"), organization_id, sdk)
        for name in ("testclient", "secondclient")
    )
