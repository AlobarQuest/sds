"""The proposal text for work a member's backup that's due starts, which the reporting module
declares (D-120; house rule 5).

The restatement, what would change, and what the client will see are declared here, filled with the
fact's one value, the member's databases by the landlord's names. What it may touch is each of
those databases, as `ItemKind.DATABASE`, so Release backs up the databases the approved version
names and no other (rule 25).
"""

from collections.abc import Mapping
from typing import Final

from sds.intake.kinds_of_fact import BACKUP_DUE, databases_in
from sds.members_and_directives.kinds_of_change import BACKUP
from sds.propose.proposal_texts import ProposalText
from sds.propose.what_it_may_touch import ItemKind


def _the_databases(values: Mapping[str, str]) -> tuple[tuple[ItemKind, str], ...]:
    return tuple((ItemKind.DATABASE, name) for name in databases_in(values))


BACKUP_TEXT: Final = ProposalText(
    fact=BACKUP_DUE.name,
    change=BACKUP.name,
    restatement="Back up the member's databases: $databases.",
    what_would_change=(
        "Each of the databases $databases is copied, and the copy is stored off the server, in the"
        " client's own storage. Nothing in the member's app, code, settings, or data changes."
    ),
    what_the_client_sees=(
        "House rule 5 backs up each member at least nightly. The backup of $databases is stored"
        " with its time, its size, and a code that shows whether it was damaged;"
        " the app keeps running while it's taken."
    ),
    may_touch=_the_databases,
)
