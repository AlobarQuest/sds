"""The proposal version of a rotation of one of SDS's own secrets, as the module that reported
the fact writes it (D-120; house rules 1 and 2).

No model writes it, and no size check counts it. It's built from the work's `SecretToRotate` alone,
which names the secret, why it's rotated, and the kind: its texts are declared here, it may touch
the one secret, as `ItemKind.SECRET`, and it names the client and no member (HQ's answer to B2,
2026-12-16). The fingerprint covers the secret and the kind, so Decide's house rule approves this
rotation and no other.
"""

from typing import Final

from sds.orchestrator.entries import SecretToRotate, WhyRotate
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

RESTATEMENT: Final = {
    WhyRotate.EXPOSED: "SDS's own secret {secret} is exposed, so it's rotated at once.",
    WhyRotate.PAST_ITS_AGE: "SDS's own secret {secret} is past its rotation age, so it's rotated.",
}
WHAT_WOULD_CHANGE: Final = (
    "A new value for {secret} is made and kept in a temporary secret. At Release it's placed where"
    " Change Manager reads it, checked at once, and swapped in; the old value is put back if a"
    " check fails. Once Change Manager has stayed healthy, the temporary secret is deleted."
)
WHAT_THE_CLIENT_SEES: Final = (
    "Change Manager keeps working throughout. The record shows the rotation, never a value."
)


def version_for_a_rotation(rotation: SecretToRotate) -> ProposalVersion:
    secret = rotation.secret
    return ProposalVersion(
        restatement=RESTATEMENT[rotation.why].format(secret=secret),
        what_would_change=WHAT_WOULD_CHANGE.format(secret=secret),
        may_touch=WhatItMayTouch(items=((ItemKind.SECRET, secret),)),
        client=rotation.client,
        member=None,
        what_the_client_sees=WHAT_THE_CLIENT_SEES,
        kind=rotation.kind,
    )
