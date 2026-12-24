"""What a rotation's stages say of each secret SDS rotates: its proposal, its lines, and why a step
didn't give done (rule 24). The two secrets are used by different things, so each has its own words;
a step's `Why` is the same value for both in the record's replies, and is said here in the secret's
own words. No text here holds a value (rule 23)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL, RECORD_PASSWORD
from sds.identity_and_secrets.rotation_call import Step, Why


@dataclass(frozen=True, kw_only=True)
class Words:
    """`{secret}` in a text is the secret's name. `whys` and `steps` hold those said otherwise than
    by their own value."""

    what_would_change: str
    what_the_client_sees: str
    can_switch: str
    switched: str
    stayed: str
    not_healthy: str
    may_be_live: str
    whys: Mapping[Why, str] = field(default_factory=dict)
    steps: Mapping[Step, str] = field(default_factory=dict)

    def why(self, why: Why) -> str:
        return self.whys.get(why, why.value)

    def step(self, step: Step) -> str:
        return self.steps.get(step, step.value)


CHANGE_MANAGERS: Final = Words(
    what_would_change=(
        "A new value for {secret} is made and kept in a temporary secret. At Release it's placed"
        " where Change Manager reads it, checked at once, and swapped in; the old value is put back"
        " if a check fails. Once Change Manager has stayed healthy, the temporary secret is"
        " deleted."
    ),
    what_the_client_sees=(
        "Change Manager keeps working throughout. The record shows the rotation, never a value."
    ),
    can_switch=(
        "SDS can change {secret}, the store holds both values, and the instance takes the new one"
        " beside the old"
    ),
    switched=(
        "Change Manager takes the new value of {secret}, which opens the instance's paths, and the"
        " old one is refused"
    ),
    stayed="Change Manager stayed healthy after the switch",
    not_healthy="Change Manager isn't healthy after the switch",
    may_be_live="what Change Manager holds",
)
THE_RECORDS: Final = Words(
    what_would_change=(
        "A new value for {secret} is made and kept in a temporary secret. At Release the landlord"
        " gives it to the instance's own role in its record, it's checked at once, and it's swapped"
        " in; the old value is put back if a check fails. Once the record still opens with the new"
        " value, the temporary secret is deleted."
    ),
    what_the_client_sees=(
        "SDS keeps working throughout. The record shows the rotation, never a value."
    ),
    can_switch=(
        "SDS can change {secret}, the store holds both values, and the landlord can change the"
        " record's role's password"
    ),
    switched="The record opens with the new value of {secret}, and the old one is refused",
    stayed="the record still opens after the switch",
    not_healthy="The record doesn't open with the secret's value after the switch",
    may_be_live="the record's role's password",
    whys={
        Why.PLACE_REFUSED: "the landlord refused to change the role's password",
        Why.PLACE_COULDNT_CHECK: "the landlord couldn't check the change of the role's password",
        Why.NOT_HEALTHY: "the record doesn't open with the secret's value",
        Why.HEALTH_COULDNT_CHECK: "whether the record opens couldn't be checked",
        Why.NEW_REFUSED: "the new value doesn't open the record",
        Why.OLD_OPENS: "the old value still opens the record",
        Why.PATHS_COULDNT_CHECK: "whether a value opens the record couldn't be checked",
    },
    steps={Step.CONFIRM: "confirm the record still opens"},
)
_WORDS: Final = {CHANGE_MANAGER_CREDENTIAL: CHANGE_MANAGERS, RECORD_PASSWORD: THE_RECORDS}


def words_of(secret: str) -> Words:
    """The words for `secret`. A work can name a secret this code no longer rotates, and its stages
    still say something: Change Manager's credential's, the first there was."""
    return _WORDS.get(secret, CHANGE_MANAGERS)
