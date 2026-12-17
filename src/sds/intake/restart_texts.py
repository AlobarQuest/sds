"""The proposal text for work an app that's down starts, which the reporting module declares (D-120;
house rule 4), and `FACT_TEXTS`, the one list of every fact's declared texts, which the wiring
joins.

The restatement, what would change, and what the client will see are declared here, filled with
the app's name, the landlord's name for it, which is the fact's one value. What it may touch is that
one app, as `ItemKind.APP`, so Release restarts the app the approved version names and no other
(rule 25).
"""

from collections.abc import Mapping
from typing import Final

from sds.intake.kinds_of_fact import APP_DOWN
from sds.intake.npm_texts import NPM_TEXT_LIST
from sds.members_and_directives.kinds_of_change import RESTART
from sds.propose.proposal_texts import ProposalText, ProposalTexts
from sds.propose.what_it_may_touch import ItemKind


def _the_app(values: Mapping[str, str]) -> tuple[tuple[ItemKind, str], ...]:
    return ((ItemKind.APP, values["app"]),)


RESTART_TEXT: Final = ProposalText(
    fact=APP_DOWN.name,
    change=RESTART.name,
    restatement="Restart the app $app, which isn't answering its health check.",
    what_would_change=(
        "The app $app is restarted, once, and its health check is read again after the restart."
        " Nothing in its code or settings changes."
    ),
    what_the_client_sees=(
        "House rule 4 restarts an app that's down by accident. The app $app may be unavailable"
        " for a short time while it restarts."
    ),
    may_touch=_the_app,
)

FACT_TEXTS: Final = ProposalTexts((*NPM_TEXT_LIST, RESTART_TEXT))
