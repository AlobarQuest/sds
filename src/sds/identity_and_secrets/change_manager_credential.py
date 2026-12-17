"""Whether a presented credential opens the instance's paths for Change Manager (HQ decision D-129).

Change Manager calls its own instance with one credential, good only for that instance. The
credential only opens the paths: it's never who acted, so this check gives no actor, only yes or no.
It's listed by fingerprint, and during a change its old and new fingerprints are both listed. Every
listed fingerprint is compared, in full and in constant time, whatever the presented one is.

A rotation changes the listing in place (`relist`), so the paths take both values during the switch
and then the new one alone, with no restart. A listing is replaced whole, in one assignment, so a
check reads one listing or the other, never a mix.
"""

import hmac
from collections.abc import Iterable

from sds.identity_and_secrets.machine_callers import MOST_FOR_ONE_ACTOR
from sds.identity_and_secrets.values import Fingerprint, SecretValue


class ChangeManagerCredential:
    """The fingerprints of the credentials that open the paths: one, or an old and a new one."""

    def __init__(self, fingerprints: Iterable[Fingerprint]) -> None:
        self._digests = _digests_of(fingerprints)

    def relist(self, fingerprints: Iterable[Fingerprint]) -> None:
        """Lists these fingerprints in place of the ones listed, refused as at `__init__`."""
        self._digests = _digests_of(fingerprints)

    def opens(self, presented: object) -> bool:
        """Whether `presented`, a secret's value, is a listed credential. Anything else opens
        nothing."""
        if type(presented) is not SecretValue:
            return False
        digest = presented.fingerprint.sha256.encode()
        matches = [hmac.compare_digest(digest, listed) for listed in self._digests]
        return any(matches)


def _digests_of(fingerprints: Iterable[Fingerprint]) -> tuple[bytes, ...]:
    listed = tuple(fingerprints)
    if not all(type(each) is Fingerprint for each in listed):
        raise ValueError("a credential is listed by its fingerprint")
    if not 1 <= len(listed) <= MOST_FOR_ONE_ACTOR:
        raise ValueError("one credential is listed, or an old and a new one during a change")
    if len(set(listed)) != len(listed):
        raise ValueError("a fingerprint is listed once")
    return tuple(each.sha256.encode() for each in listed)
