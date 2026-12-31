"""SDS's real kinds of change, declared once (D-122), and the kinds each house rule covers.

The two dependency updates are in the Update service. `SECURITY_PATCH` is the kind house rule 7
covers: a dependency moved to the lowest published version outside a known vulnerability's range.
`ROTATION` is the kind house rules 1 and 2 cover: a secret SDS makes for itself, changed in place,
whether it's exposed, past its rotation age, or one the Warden asked to have rotated. `RESTART` is
the kind house rule 4 covers: a member's app that's down by accident, restarted. `BACKUP` is the
kind house rule 5 covers: a member's databases, each backed up. Each kind has its own check at
Verify, which code declares there. Every other part imports these kinds from here and never writes
their names again.

`DIRECTIVES_ON_OFFER` are the kinds a client can turn a directive on for: only updates within a
major version. A directive already in force for another kind stays until the client removes it.

`HOUSE_RULE_KINDS` gives, for each house rule's number, the kinds of change it covers, as what's
known of a member gives them to `coverage.what_covers`: house rule 7 covers `SECURITY_PATCH` for
every member, whatever the client's directives; house rules 1 and 2 cover `ROTATION`; house rule 4
covers `RESTART`, and house rule 5 `BACKUP`, each unless it's turned off for the member; and no
other house rule covers a kind yet. `house_rules_covering` gives the house rules that cover a kind
for the client's instance, which has no member, no directive, and no house rule turned off: a
rotation's work names no member (HQ's answer to B2, 2026-12-16). House rule 1 is about an exposed
credential, so it doesn't cover a rotation the Warden asked for; house rule 2 does (D-194).
"""

from types import MappingProxyType
from typing import Final

from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES, HouseRule

WITHIN_ITS_MAJOR_VERSION: Final = KindOfChange("a dependency update within its major version")
TO_A_NEW_MAJOR_VERSION: Final = KindOfChange("a dependency update to a new major version")
SECURITY_PATCH: Final = KindOfChange("a security patch")
ROTATION: Final = KindOfChange("a rotation of a secret SDS makes for itself")
RESTART: Final = KindOfChange("a restart of a member's app that's down")
BACKUP: Final = KindOfChange("a backup of a member's databases")

KINDS_OF_CHANGE: Final = Declared(
    "kind of change",
    [WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION, SECURITY_PATCH, ROTATION, RESTART, BACKUP],
)

DIRECTIVES_ON_OFFER: Final = (WITHIN_ITS_MAJOR_VERSION,)

ABOUT_AN_EXPOSURE: Final = 1
_COVERED: Final = {
    ABOUT_AN_EXPOSURE: frozenset({ROTATION}),
    2: frozenset({ROTATION}),
    4: frozenset({RESTART}),
    5: frozenset({BACKUP}),
    7: frozenset({SECURITY_PATCH}),
}
HOUSE_RULE_KINDS: Final = MappingProxyType(
    {rule.number: _COVERED.get(rule.number, frozenset()) for rule in HOUSE_RULES}
)


def house_rules_covering(
    kind: KindOfChange, *, the_warden_asked: bool = False
) -> tuple[HouseRule, ...]:
    """The house rules that cover `kind` for the client's instance, in their order.
    `the_warden_asked` is whether the work is a rotation the Warden asked for."""
    covering = (rule for rule in HOUSE_RULES if kind in HOUSE_RULE_KINDS[rule.number])
    return tuple(
        rule for rule in covering if not (the_warden_asked and rule.number == ABOUT_AN_EXPOSURE)
    )
