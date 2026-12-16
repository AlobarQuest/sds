"""SDS's real kinds of change, declared once (D-122), and the kinds each house rule covers.

The two dependency updates are in the Update service. `SECURITY_PATCH` is the kind house rule 7
covers: a dependency moved to the lowest published version outside a known vulnerability's range.
Each kind has its own check at Verify, which code declares there. Every other part imports these
kinds from here and never writes their names again.

`HOUSE_RULE_KINDS` gives, for each house rule's number, the kinds of change it covers, as what's
known of a member gives them to `coverage.what_covers`: house rule 7 covers `SECURITY_PATCH` for
every member, whatever the client's directives, and no other house rule covers a kind yet.
"""

from types import MappingProxyType
from typing import Final

from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES

WITHIN_ITS_MAJOR_VERSION: Final = KindOfChange("a dependency update within its major version")
TO_A_NEW_MAJOR_VERSION: Final = KindOfChange("a dependency update to a new major version")
SECURITY_PATCH: Final = KindOfChange("a security patch")

KINDS_OF_CHANGE: Final = Declared(
    "kind of change", [WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION, SECURITY_PATCH]
)

HOUSE_RULE_KINDS: Final = MappingProxyType(
    {rule.number: frozenset({SECURITY_PATCH} if rule.number == 7 else ()) for rule in HOUSE_RULES}
)
