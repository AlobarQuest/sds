"""The callers of the landlord's three onboarding asks, part of the secret store module's landlord
caller (D-130): create a member's app, its database, and the client's Change Manager. Each ask's
contract is in its own file, what they share in `landlord_create_reply`, and how an ask is sent in
`landlord_replies`. Nothing calls them yet: the onboarding tool isn't settled.

The landlord credential is read from where it's placed at each ask and goes only into the
Authorization header, through the outbound guard with a permit for the ask's own path alone; it's
scrubbed from every reason (rule 23). The guard never sends a POST twice; asking again is the
caller's choice, and safe (rule 21).
"""

from dataclasses import replace

from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH, AppAsk
from sds.identity_and_secrets.landlord_create_change_manager import (
    CREATE_CHANGE_MANAGER_PATH,
    ChangeManagerAsk,
)
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH, DatabaseAsk
from sds.identity_and_secrets.landlord_create_reply import (
    Create,
    CreateAnswer,
    CreateAsk,
    couldnt_create,
    create_answer_from,
)
from sds.identity_and_secrets.landlord_replies import (
    Refusal,
    is_a_name,
    post_permit,
    read_credential,
    send_ask,
)
from sds.identity_and_secrets.outbound import Outbound, seconds
from sds.identity_and_secrets.placed_file import PlacedCredential
from sds.identity_and_secrets.private_hosts import is_a_private_name
from sds.identity_and_secrets.values import scrub


class CreateCaller:
    def __init__(
        self, host: str, credential: PlacedCredential, outbound: Outbound, *, timeout: float
    ) -> None:
        if not is_a_private_name(host):
            raise ValueError("the landlord's host is its container's name, with no port")
        if not callable(getattr(credential, "read", None)):
            raise ValueError("a caller takes where its credential is placed, as a source")
        if not isinstance(outbound, Outbound):
            raise ValueError("a caller sends through the outbound guard")
        self._host = host
        self._credential = credential
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def __repr__(self) -> str:
        return f"CreateCaller({self._host})"

    def create_app(self, ask: AppAsk) -> CreateAnswer:
        """Asks the landlord to create the member's app `ask` names. Asking again is safe."""
        return self._create(CREATE_APP_PATH, ask)

    def create_database(self, ask: DatabaseAsk) -> CreateAnswer:
        """Asks the landlord to create the member's database `ask` names. Asking again is safe."""
        return self._create(CREATE_DATABASE_PATH, ask)

    def create_change_manager(self, ask: ChangeManagerAsk) -> CreateAnswer:
        """Asks the landlord to create the client's Change Manager `ask` names. Asking again is
        safe."""
        return self._create(CREATE_CHANGE_MANAGER_PATH, ask)

    def _create(self, path: str, ask: CreateAsk) -> CreateAnswer:
        if not all(is_a_name(name) for name in ask.names()):
            return CreateAnswer(Create.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_create(credential)
        permit = post_permit(self._host, path)
        reply = send_ask(
            self._outbound, self._host, path, permit, credential, ask.body(), self._timeout
        )
        if isinstance(reply, str):
            answer = couldnt_create(reply)
        else:
            answer = create_answer_from(reply.status, reply.body, ask.resource)
        return replace(answer, reason=scrub(answer.reason, [credential]))
