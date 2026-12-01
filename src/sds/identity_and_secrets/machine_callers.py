"""Which actor a machine caller is, from the credential it presents (rules 11 and 31).

Only an instance or a module is a machine caller. Each known credential is listed by fingerprint,
with the one actor it stands for; during a change, an actor's old and new credentials are both
listed. Anything else gives no actor.
"""

import hmac
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.values import Fingerprint, fingerprint_of
from sds.orchestrator.actors import Actor, ActorKind

MACHINE_CALLERS: Final = frozenset({ActorKind.INSTANCE, ActorKind.MODULE})
# An actor's credential, and during a change its old one beside its new one.
MOST_FOR_ONE_ACTOR: Final = 2


class NotAMachineCaller(PermissionError):
    """The credential names no actor. The message is the same for every case, and names nothing."""

    def __init__(self) -> None:
        super().__init__("the credential names no known machine caller")


@dataclass(frozen=True)
class MachineCredential:
    fingerprint: Fingerprint
    actor: Actor

    def __post_init__(self) -> None:
        if not isinstance(self.fingerprint, Fingerprint):
            raise ValueError("a machine credential is listed by its fingerprint")
        if not isinstance(self.actor, Actor):
            raise ValueError("a machine credential names the actor it stands for")
        if self.actor.kind not in MACHINE_CALLERS:
            raise ValueError(f"{self.actor.kind.value} is never a machine caller")


class MachineCallers:
    """An instance's known machine credentials. A list that names anyone twice over is refused."""

    def __init__(self, credentials: Iterable[MachineCredential]) -> None:
        listed = tuple(credentials)
        if not all(isinstance(credential, MachineCredential) for credential in listed):
            raise ValueError("the list holds only machine credentials")
        fingerprints = Counter(credential.fingerprint for credential in listed)
        if any(count > 1 for count in fingerprints.values()):
            raise ValueError("a fingerprint is listed once, for one actor")
        actors = Counter(credential.actor for credential in listed)
        if any(count > MOST_FOR_ONE_ACTOR for count in actors.values()):
            raise ValueError("an actor has one credential, or an old and a new one during a change")
        self._listed = listed

    def actor_for(self, presented: object) -> Actor:
        """The actor `presented` stands for. Every listed fingerprint is compared, in full."""
        if not isinstance(presented, str) or not presented.strip():
            raise NotAMachineCaller
        digest = fingerprint_of(presented).sha256.encode()
        found = [
            credential.actor
            for credential in self._listed
            if hmac.compare_digest(digest, credential.fingerprint.sha256.encode())
        ]
        if len(found) != 1:
            raise NotAMachineCaller
        return found[0]
