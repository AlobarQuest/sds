"""The model's credential, read by name from the client's other project at each send (D-170;
rules 12, 13, 23).

One name, `MODEL_SECRET`, whichever way the instance's setting picks: the client's own key at their
model vendor, or, for ProtoClient, the token of the Warden's subscription. The store that serves it
reads the client's other project, which the instance's access token only reads. `ModelSecret`
gives the value to the model station's adapter, the one part that sends it, and keeps it nowhere:
each send reads it again, so it can be rotated in place without a restart.
"""

from typing import Final

from sds.identity_and_secrets.store import Read, SecretStore, read
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client

MODEL_SECRET: Final = "model_secret"


class ModelSecret:
    def __init__(self, store: SecretStore, client: Client) -> None:
        self._store = store
        self._client = client

    def __repr__(self) -> str:
        return f"ModelSecret({MODEL_SECRET})"

    def __call__(self) -> SecretValue | None:
        """The credential's value, or None when the store doesn't give it."""
        answer = read(self._store, self._client, MODEL_SECRET)
        return answer.value if answer.answer is Read.THE_VALUE else None
