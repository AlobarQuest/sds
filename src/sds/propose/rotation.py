"""The proposal version of a rotation of one of SDS's own secrets, as the secret store module
(`WRITER`) writes it, whoever reported the fact or asked (D-120; house rules 1 and 2; rule 11).

No model writes it, and no size check counts it. It's built from the work's `SecretToRotate` alone,
which names the secret, why it's rotated, and the kind: its texts are declared here and in
`rotation_words`, it may touch the one secret, as `ItemKind.SECRET`, and it names the client and no
member (HQ's answer to B2, 2026-12-16). The fingerprint covers the secret and the kind, so Decide's
house rule approves this rotation and no other."""

from typing import Final

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.rotation_words import words_of
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import SecretToRotate, WhyRotate
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

WRITER: Final = Actor(ActorKind.MODULE, SECRET_STORE)
RESTATEMENT: Final = {
    WhyRotate.EXPOSED: "SDS's own secret {secret} is exposed, so it's rotated at once.",
    WhyRotate.PAST_ITS_AGE: "SDS's own secret {secret} is past its rotation age, so it's rotated.",
    WhyRotate.THE_WARDEN_ASKED: (
        "SDS's own secret {secret} is rotated because App Wardens asked for it."
    ),
}


def version_for_a_rotation(rotation: SecretToRotate) -> ProposalVersion:
    secret, words = rotation.secret, words_of(rotation.secret)
    return ProposalVersion(
        restatement=RESTATEMENT[rotation.why].format(secret=secret),
        what_would_change=words.what_would_change.format(secret=secret),
        may_touch=WhatItMayTouch(items=((ItemKind.SECRET, secret),)),
        client=rotation.client,
        member=None,
        what_the_client_sees=words.what_the_client_sees,
        kind=rotation.kind,
    )
